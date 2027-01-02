import asyncio
import itertools
from collections.abc import Callable, Collection, Coroutine, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from enum import Enum, auto
from typing import Literal

from voicewell.gpus.runpod import (
    Card,
    CardAndDisk,
    GpuId,
    GpuState,
    MachineId,
    PlacedGpu,
    Refused,
    RentedGpu,
    RunPodFailed,
)
from voicewell.shared.clock import Clock
from voicewell.shared.tasks import first_done, started

_DISK_DOLLARS_PER_GB_HOUR = Decimal("0.0002")


@dataclass(frozen=True)
class CardWithoutDisk:
    name: str
    dollars_per_hour_without_disk: Decimal
    memory_gb: int
    maker: str

    def with_disk(self, disk_gb: int) -> Card:
        dollars_per_hour = self.dollars_per_hour_without_disk + _DISK_DOLLARS_PER_GB_HOUR * disk_gb
        return Card(self.name, dollars_per_hour, self.memory_gb, self.maker)


A_CARD = CardWithoutDisk("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")


class Trouble(Enum):
    REFUSED = auto()
    NOT_REACHED = auto()
    ANSWER_LOST = auto()


type Ask = Literal["cards", "rent", "rented", "placed", "log", "end"]


@dataclass(frozen=True)
class FakeGpu:
    id: GpuId
    name: str
    machine: MachineId
    data_center: str
    card: Card
    disk_gb: int
    start_script: str
    settings: Mapping[str, str]
    rented_at: datetime
    stop_at: datetime
    ended_at: datetime | None


class FakeRunPod:
    def __init__(
        self,
        clock: Clock,
        cards: Sequence[CardWithoutDisk] = (A_CARD,),
        program: Callable[[Mapping[str, str]], Coroutine[object, object, None]] | None = None,
    ) -> None:
        self._clock = clock
        self._program = program
        self._numbers = itertools.count(1)
        self._gpus: dict[GpuId, FakeGpu] = {}
        self.programs: dict[GpuId, asyncio.Task[None]] = {}
        self.printed: dict[GpuId, list[str]] = {}
        self._offered = tuple(cards)
        self._is_free: Callable[[Card], bool] = lambda _card: True
        self._trouble: Callable[[Ask], Trouble | None] = lambda _ask: None
        self._seconds: Callable[[Ask], float] = lambda _ask: 0
        self._shown: Callable[[RentedGpu], RentedGpu | None] = lambda gpu: gpu

    def offers(self, *cards: CardWithoutDisk) -> None:
        self._offered = cards

    def has_free(self, is_free: Callable[[Card], bool]) -> None:
        self._is_free = is_free

    def meets(self, trouble: Callable[[Ask], Trouble | None]) -> None:
        self._trouble = trouble

    def takes(self, seconds: Callable[[Ask], float]) -> None:
        self._seconds = seconds

    def shows(self, shown: Callable[[RentedGpu], RentedGpu | None]) -> None:
        self._shown = shown

    @property
    def gpus(self) -> list[FakeGpu]:
        return list(self._gpus.values())

    @property
    def still_rented(self) -> list[FakeGpu]:
        return [gpu for gpu in self.gpus if gpu.ended_at is None]

    async def cards(self, disks_gb: Collection[int]) -> Mapping[int, list[Card]]:
        return await self._asked(
            "cards", lambda: {disk_gb: [card.with_disk(disk_gb) for card in self._offered] for disk_gb in disks_gb}
        )

    async def rent(
        self, name: str, wanted: CardAndDisk, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | None:
        def rented() -> GpuId | None:
            if not self._is_free(wanted.card):
                return None
            number, now = next(self._numbers), self._clock.now()
            reach_it = {setting: value for setting, value in settings.items() if value}
            gpu = FakeGpu(
                GpuId(f"gpu-{number}"),
                name,
                MachineId(f"machine-{number}"),
                "EU-RO-1",
                wanted.card,
                wanted.disk_gb,
                start_script,
                reach_it,
                now,
                stop_at,
                ended_at=None,
            )
            self._gpus[gpu.id] = gpu
            self.printed[gpu.id] = [f"{gpu.id} is up"]
            if self._program is not None:
                self.programs[gpu.id] = started(self._run(gpu, self._program))
            return gpu.id

        return await self._asked("rent", rented)

    async def rented(self) -> list[RentedGpu]:
        return await self._asked(
            "rented", lambda: [shown for gpu in self.still_rented if (shown := self._shown(self._listed(gpu)))]
        )

    async def placed(self) -> list[PlacedGpu]:
        return await self._asked(
            "placed",
            lambda: [
                PlacedGpu(gpu.id, gpu.name, gpu.machine, gpu.data_center, gpu.card.name, gpu.rented_at)
                for gpu in self.still_rented
            ],
        )

    async def log(self, gpu: GpuId) -> str | None:
        return await self._asked("log", lambda: self._logged(self._gpus[gpu]))

    async def end(self, gpu: GpuId) -> None:
        await self._asked("end", lambda: self._end(gpu))

    async def _asked[Answer](self, ask: Ask, done: Callable[[], Answer]) -> Answer:
        trouble, seconds = self._trouble(ask), self._seconds(ask)
        await self._wait(seconds / 2)
        if trouble is Trouble.REFUSED:
            raise Refused(f"the fake RunPod refused to {ask}")
        if trouble is Trouble.NOT_REACHED:
            raise RunPodFailed("the fake RunPod can't be reached")
        answer = done()
        await self._wait(seconds / 2)
        if trouble is Trouble.ANSWER_LOST:
            raise RunPodFailed("the fake RunPod's answer was lost")
        return answer

    async def _wait(self, seconds: float) -> None:
        if seconds:
            await self._clock.sleep(seconds)

    async def _run(self, gpu: FakeGpu, program: Callable[[Mapping[str, str]], Coroutine[object, object, None]]) -> None:
        until_stop = (gpu.stop_at - self._clock.now()).total_seconds()
        running = started(program(gpu.settings))
        try:
            await first_done(running, self._clock.sleep(until_stop))
            if running.done() and not self._is_stopped(gpu):
                self._end(gpu.id)
        finally:
            running.cancel()

    def _end(self, gpu: GpuId) -> None:
        if self._gpus[gpu].ended_at is None:
            self._gpus[gpu] = replace(self._gpus[gpu], ended_at=self._clock.now())
            if gpu in self.programs:
                self.programs[gpu].cancel()

    def _logged(self, gpu: FakeGpu) -> str | None:
        if gpu.ended_at is not None:
            return None
        printed = "".join(f"Container: {line}\n" for line in self.printed[gpu.id])
        return f"System: {gpu.id} started its container\n{printed}"

    def _is_stopped(self, gpu: FakeGpu) -> bool:
        return self._clock.now() >= gpu.stop_at

    def _listed(self, gpu: FakeGpu) -> RentedGpu:
        state = GpuState.STOPPED if self._is_stopped(gpu) else GpuState.RUNNING
        return RentedGpu(gpu.id, gpu.name, state, gpu.card.name, gpu.card.dollars_per_hour, gpu.rented_at)
