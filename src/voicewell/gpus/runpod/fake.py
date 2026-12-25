import asyncio
import itertools
import traceback
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum, auto
from typing import Literal

from voicewell.gpus.runpod import Card, GpuState, Refused, RentedGpu, RunPodFailed
from voicewell.shared.clock import Clock

A_CARD = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")


class Trouble(Enum):
    REFUSED = auto()
    NOT_REACHED = auto()
    ANSWER_LOST = auto()


type Ask = Literal["cards", "rent", "rented", "log", "end"]


@dataclass
class FakeGpu:
    id: str
    name: str
    card: Card
    start_script: str
    settings: Mapping[str, str]
    rented_at: datetime
    stop_at: datetime
    ended_at: datetime | None = None
    task: asyncio.Task[None] | None = None


class FakeRunPod:
    def __init__(
        self,
        clock: Clock,
        cards: Sequence[Card] = (A_CARD,),
        program: Callable[[Mapping[str, str]], Awaitable[None]] | None = None,
    ) -> None:
        self._clock = clock
        self._program = program
        self._ids = (f"gpu-{number}" for number in itertools.count(1))
        self._rented: dict[str, FakeGpu] = {}
        self.gpus: list[FakeGpu] = []
        self._offered = tuple(cards)
        self._is_free: Callable[[Card], bool] = lambda _card: True
        self._trouble: Callable[[Ask], Trouble | None] = lambda _ask: None
        self._seconds: Callable[[Ask], float] = lambda _ask: 0
        self._shown: Callable[[RentedGpu], RentedGpu | None] = lambda gpu: gpu

    def offers(self, *cards: Card) -> None:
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
    def still_rented(self) -> list[FakeGpu]:
        return list(self._rented.values())

    def exits(self, gpu: FakeGpu) -> None:
        if not self._is_stopped(gpu):
            self._end(gpu.id)

    async def cards(self) -> list[Card]:
        return await self._asked("cards", lambda: list(self._offered))

    async def rent(
        self, name: str, card: Card, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> str | None:
        def rented() -> str | None:
            if not self._is_free(card):
                return None
            gpu = FakeGpu(next(self._ids), name, card, start_script, dict(settings), self._clock.now(), stop_at)
            self.gpus.append(gpu)
            self._rented[gpu.id] = gpu
            if self._program is not None:
                gpu.task = asyncio.create_task(self._run(gpu, self._program))
            return gpu.id

        return await self._asked("rent", rented)

    async def rented(self) -> list[RentedGpu]:
        return await self._asked(
            "rented", lambda: [shown for gpu in self._rented.values() if (shown := self._shown(self._listed(gpu)))]
        )

    async def log(self, gpu: str) -> str | None:
        logged = f"System: {gpu} started its container\nContainer: {gpu} is up\n"
        return await self._asked("log", lambda: logged if gpu in self._rented else None)

    async def end(self, gpu: str) -> None:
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

    async def _run(self, gpu: FakeGpu, program: Callable[[Mapping[str, str]], Awaitable[None]]) -> None:
        until_stop = (gpu.stop_at - self._clock.now()).total_seconds()
        running = asyncio.ensure_future(program(gpu.settings))
        stop = asyncio.ensure_future(self._clock.sleep(until_stop))
        try:
            await asyncio.wait((running, stop), return_when=asyncio.FIRST_COMPLETED)
            if running.done():
                if (failed := running.exception()) is not None:
                    traceback.print_exception(failed)
                self.exits(gpu)
        finally:
            running.cancel()
            stop.cancel()

    def _end(self, gpu: str) -> None:
        if (ended := self._rented.pop(gpu, None)) is not None:
            ended.ended_at = self._clock.now()
            if ended.task is not None:
                ended.task.cancel()

    def _is_stopped(self, gpu: FakeGpu) -> bool:
        return self._clock.now() >= gpu.stop_at

    def _listed(self, gpu: FakeGpu) -> RentedGpu:
        state = GpuState.STOPPED if self._is_stopped(gpu) else GpuState.RUNNING
        return RentedGpu(gpu.id, gpu.name, state, gpu.card.name, gpu.card.dollars_per_hour, gpu.rented_at)
