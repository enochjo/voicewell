import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from voicewell.front_desk.sessions import starts_came_to
from voicewell.gpus.runpod import GpuId, PlacedGpu, RunPod
from voicewell.hosting.database import Database
from voicewell.shared.clock import Clock
from voicewell.shared.gpu_steps import Step, StepReached, steps_in
from voicewell.shared.tasks import started, stopped, tried

__all__ = ["GpuStart", "GpuStarts"]

_LOOKED_AT_EVERY = timedelta(seconds=15)
_STILL_THERE_FOR = timedelta(minutes=1)
_LAST_STEP: Step = "loaded"


@dataclass(frozen=True)
class GpuStart:
    gpu: PlacedGpu
    reached: Sequence[StepReached]
    session_came_to: datetime | Literal["cancelled"] | None
    seen_at: datetime
    is_still_there: bool


@dataclass(frozen=True)
class _SeenGpu(PlacedGpu):
    seen_at: datetime


@dataclass(frozen=True)
class _StepRow:
    gpu: GpuId
    step: Step
    at: datetime


class GpuStarts:
    def __init__(self, database: Database, runpod: RunPod, clock: Clock) -> None:
        self._database = database
        self._runpod = runpod
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS gpu_starts (gpu TEXT PRIMARY KEY, name TEXT NOT NULL, machine TEXT NOT NULL, "
                "data_center TEXT, card TEXT NOT NULL, rented_at TEXT NOT NULL, seen_at TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS gpu_steps (gpu TEXT NOT NULL REFERENCES gpu_starts, step TEXT NOT NULL, "
                "at TEXT NOT NULL, PRIMARY KEY (gpu, step))"
            )

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        watching = started(self._watching())
        try:
            yield
        finally:
            await stopped([watching])

    def newest_first(self) -> list[GpuStart]:
        came_to = starts_came_to(self._database)
        steps = self._database.read("SELECT * FROM gpu_steps ORDER BY rowid", _StepRow)
        gpus = self._database.read("SELECT * FROM gpu_starts ORDER BY rented_at DESC", _SeenGpu)
        there_since = self._clock.now() - _STILL_THERE_FOR
        return [
            GpuStart(
                gpu,
                [StepReached(row.step, row.at) for row in steps if row.gpu == gpu.gpu],
                came_to.get(gpu.name),
                gpu.seen_at,
                is_still_there=gpu.seen_at >= there_since,
            )
            for gpu in gpus
        ]

    async def _watching(self) -> None:
        while True:
            await tried(self._look(), if_it_fails="The GPUs on the account couldn't be looked at; it is tried again")
            await self._clock.sleep(_LOOKED_AT_EVERY.total_seconds())

    async def _look(self) -> None:
        placed = await self._runpod.placed()
        with self._database.changing() as tables:
            for gpu in placed:
                tables.execute(
                    "INSERT INTO gpu_starts VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET "
                    "seen_at = excluded.seen_at, data_center = COALESCE(data_center, excluded.data_center)",
                    gpu.gpu,
                    gpu.name,
                    gpu.machine,
                    gpu.data_center,
                    gpu.card,
                    gpu.rented_at,
                    self._clock.now(),
                )
        done = self._database.read("SELECT gpu FROM gpu_steps WHERE step = ?", GpuId, _LAST_STEP)
        await asyncio.gather(
            *(
                tried(
                    self._keep_steps(gpu.gpu), if_it_fails=f"The log of {gpu.name} couldn't be read; it is tried again"
                )
                for gpu in placed
                if gpu.gpu not in done
            )
        )

    async def _keep_steps(self, gpu: GpuId) -> None:
        reached = steps_in(await self._runpod.log(gpu) or "")
        with self._database.changing() as tables:
            for each in reached:
                tables.execute("INSERT INTO gpu_steps VALUES (?, ?, ?) ON CONFLICT DO NOTHING", gpu, each.step, each.at)
