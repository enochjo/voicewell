from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.front_desk.sessions import went_live
from voicewell.gpus import Install, install_in
from voicewell.gpus.runpod import GpuId, MachineId, PlacedGpu, RunPod
from voicewell.hosting.database import Database
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import started, stopped, tried

__all__ = ["GpuStart", "GpuStarts"]

_LOOKED_AT_EVERY = timedelta(seconds=15)


@dataclass(frozen=True)
class GpuStart:
    gpu: PlacedGpu
    seen_at: datetime
    install: Install | None
    live_at: datetime | None


@dataclass(frozen=True)
class _Row:
    gpu: GpuId
    name: str
    machine: MachineId
    data_center: str | None
    card: str
    rented_at: datetime
    seen_at: datetime
    began_at: datetime | None
    installed_at: datetime | None

    def start(self, live_at: datetime | None) -> GpuStart:
        gpu = PlacedGpu(self.gpu, self.name, self.machine, self.data_center, self.card, self.rented_at)
        install = Install(self.began_at, self.installed_at) if self.began_at and self.installed_at else None
        return GpuStart(gpu, self.seen_at, install, live_at)


class GpuStarts:
    def __init__(self, database: Database, runpod: RunPod, clock: Clock) -> None:
        self._database = database
        self._runpod = runpod
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS gpu_starts (gpu TEXT PRIMARY KEY, name TEXT NOT NULL, machine TEXT NOT NULL, "
                "data_center TEXT, card TEXT NOT NULL, rented_at TEXT NOT NULL, seen_at TEXT NOT NULL, "
                "began_at TEXT, installed_at TEXT)"
            )

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        watching = started(self._watching())
        try:
            yield
        finally:
            await stopped([watching])

    def newest_first(self) -> list[GpuStart]:
        live_at = went_live(self._database)
        rows = self._database.read("SELECT * FROM gpu_starts ORDER BY rented_at DESC", _Row)
        return [row.start(live_at.get(row.name)) for row in rows]

    async def _watching(self) -> None:
        while True:
            await tried(self._look(), if_it_fails="The GPUs on the account couldn't be looked at; it is tried again")
            await self._clock.sleep(_LOOKED_AT_EVERY.total_seconds())

    async def _look(self) -> None:
        placed = await self._runpod.placed()
        with self._database.changing() as tables:
            for gpu in placed:
                tables.execute(
                    "INSERT INTO gpu_starts VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL) ON CONFLICT DO NOTHING",
                    gpu.gpu,
                    gpu.name,
                    gpu.machine,
                    gpu.data_center,
                    gpu.card,
                    gpu.rented_at,
                    self._clock.now(),
                )
        installed = self._database.read("SELECT gpu FROM gpu_starts WHERE installed_at IS NOT NULL", GpuId)
        for gpu in placed:
            if gpu.gpu not in installed:
                await tried(
                    self._look_at(gpu.gpu), if_it_fails=f"The log of {gpu.name} couldn't be read; it is tried again"
                )

    async def _look_at(self, gpu: GpuId) -> None:
        install = install_in(await self._runpod.log(gpu) or "")
        with self._database.changing() as tables:
            tables.execute(
                "UPDATE gpu_starts SET seen_at = ?, began_at = ?, installed_at = ? WHERE gpu = ?",
                self._clock.now(),
                None if install is None else install.began_at,
                None if install is None else install.ended_at,
                gpu,
            )
