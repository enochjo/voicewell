"""The RunPod port's one fake: GPUs that run a program in this process, on a RunPod that fails as it is told to."""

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
    """What goes wrong with one ask of RunPod."""

    # RunPod says no, and does nothing.
    REFUSED = auto()
    # The ask never reaches RunPod, so it does nothing.
    NOT_REACHED = auto()
    # RunPod does what was asked, and its answer never comes.
    ANSWER_LOST = auto()


# The port's asks, by their names.
type Ask = Literal["cards", "rent", "rented", "log", "end"]


@dataclass
class FakeGpu:
    """One GPU ever rented on the fake: what it was rented with, and when it was ended, None while it is rented."""

    id: str
    name: str
    card: Card
    start_script: str
    settings: Mapping[str, str]
    rented_at: datetime
    stop_at: datetime
    ended_at: datetime | None = None
    # What runs its program, if it has one.
    task: asyncio.Task[None] | None = None


class FakeRunPod:
    """A RunPod on `clock`, offering `cards`. Each GPU rented runs until it is ended, stopped or `exits`, or, given a
    `program`, until that ends, which gets the GPU's settings and runs in place of its start script. A program needs a
    clock its sleeps don't move. The functions kept public say how RunPod behaves from then on, at random if they do."""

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
        # Every GPU ever rented, in the order rented.
        self.gpus: list[FakeGpu] = []
        self.cards_offered = list(cards)
        # Whether a Card has a GPU free, asked each time one is to be rented.
        self.has_free: Callable[[Card], bool] = lambda _card: True
        # What goes wrong with an ask, asked for each.
        self.trouble: Callable[[Ask], Trouble | None] = lambda _ask: None
        # How many seconds an ask takes, asked for each: half pass before RunPod does it, half before its answer comes.
        self.takes: Callable[[Ask], float] = lambda _ask: 0
        # What the list shows of a GPU, asked for each GPU at each list: None leaves it out, though it runs on.
        self.shows: Callable[[RentedGpu], RentedGpu | None] = lambda gpu: gpu

    @property
    def still_rented(self) -> list[FakeGpu]:
        """Every GPU not yet ended, so still billed, stopped ones too, in the order rented."""
        return list(self._rented.values())

    def exits(self, gpu: FakeGpu) -> None:
        """What runs on `gpu` ends, so RunPod deletes it. One already stopped or ended stays as it is."""
        if not self._is_stopped(gpu):
            self._end(gpu.id)

    async def cards(self) -> list[Card]:
        return await self._asked("cards", lambda: list(self.cards_offered))

    async def rent(
        self, name: str, card: Card, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> str | None:
        def rented() -> str | None:
            if not self.has_free(card):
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
            "rented", lambda: [shown for gpu in self._rented.values() if (shown := self.shows(self._listed(gpu)))]
        )

    async def log(self, gpu: str) -> str | None:
        logged = f"System: {gpu} started its container\nContainer: {gpu} is up\n"
        return await self._asked("log", lambda: logged if gpu in self._rented else None)

    async def end(self, gpu: str) -> None:
        await self._asked("end", lambda: self._end(gpu))

    async def _asked[Answer](self, ask: Ask, done: Callable[[], Answer]) -> Answer:
        """What RunPod answers `ask`, which it does by `done`, or how it fails."""
        trouble, seconds = self.trouble(ask), self.takes(ask)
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
        """Runs `program` on `gpu` until it ends, which ends the GPU, or RunPod stops it. A failure is printed."""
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
        """Ends the GPU whose id is `gpu`, if it is still rented."""
        if (ended := self._rented.pop(gpu, None)) is not None:
            ended.ended_at = self._clock.now()
            if ended.task is not None:
                ended.task.cancel()

    def _is_stopped(self, gpu: FakeGpu) -> bool:
        return self._clock.now() >= gpu.stop_at

    def _listed(self, gpu: FakeGpu) -> RentedGpu:
        state = GpuState.STOPPED if self._is_stopped(gpu) else GpuState.RUNNING
        return RentedGpu(gpu.id, gpu.name, state, gpu.card.name, gpu.card.dollars_per_hour, gpu.rented_at)
