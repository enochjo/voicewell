"""The stepped clock: the shared clock moved only at once, by exactly as long as asked. The Played table plays a
session on it, so the Benchmark plays its Clips on it, and tests use it as the clock's fake. No deployed program loads
it."""

import asyncio
import math
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import cast


class SteppedClock:
    """A Clock whose time moves only at once, by exactly as long as asked: by each step, and by each sleep unless made
    `moved_only_by_steps`, when a sleep instead waits for steps to reach its end. It can be held back from a moment
    until some work is done. It starts at midnight UTC on 1 January 2026."""

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 1, tzinfo=UTC)
        self._moved_only_by_steps = False
        self._settling = False
        # Each sleep still waiting for steps to reach its end, with that end.
        self._sleeping: list[tuple[datetime, asyncio.Future[None]]] = []
        # Each piece of work out that no step may reach the moment beside it before it is done.
        self._held: list[tuple[datetime, asyncio.Future[object]]] = []

    @classmethod
    def moved_only_by_steps(cls) -> "SteppedClock":
        """A stepped clock that no sleep moves: only steps do."""
        clock = cls()
        clock._moved_only_by_steps = True
        return clock

    @classmethod
    def settling(cls) -> "SteppedClock":
        """A stepped clock that no sleep moves, the only clock stepped on its loop: each step waits until nothing due on
        the loop is left, so each step finds the same however long real work took."""
        clock = cls()
        clock._moved_only_by_steps = clock._settling = True
        return clock

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        if not self._moved_only_by_steps:
            self._moved(seconds)
            return
        woken = asyncio.get_running_loop().create_future()
        self._sleeping.append((self._now + timedelta(seconds=seconds), woken))
        self._moved(0)
        await woken

    async def step(self, seconds: float) -> None:
        """Moves the clock on by `seconds`, ending every sleep that has reached its end, once no work held
        back from that moment is out and, if settling, nothing due is left; what it wakes goes on before it returns."""
        reaching = self._now + timedelta(seconds=seconds)
        loop = asyncio.get_running_loop()
        while True:
            if out := [work for end, work in self._held if end <= reaching and not work.done()]:
                await asyncio.wait(out)
            # The loop's queue of what is due, which asyncio keeps to itself.
            elif self._settling and loop._ready:  # type: ignore[attr-defined]  # noqa: SLF001 - asyncio offers no such queue
                await asyncio.sleep(0)
            else:
                break
        if self._moved(seconds):
            await asyncio.sleep(0)

    async def run_on(self, seconds: float) -> None:
        """Moves the clock on by `seconds`, stopping on the way at each moment a sleep ends, and lets all then due be done."""
        until = self._now + timedelta(seconds=seconds)
        # What is due now may sleep first, so it is let go on before the first sleep's end is looked for.
        await self.step(0)
        while (left := (until - self._now).total_seconds()) > 0:
            await self.step(min(left, self._until_woken()))
            await self.step(0)

    async def run_until[T](self, done: Awaitable[T]) -> T:
        """What `done` comes to, the clock moving on from each sleep's end to the next until then."""
        waiting = asyncio.ensure_future(done)
        await self.step(0)
        while not waiting.done():
            assert self._sleeping, "nothing sleeps on the clock, so what is waited for would never come"
            await self.step(self._until_woken())
            await self.step(0)
        return await waiting

    async def done_after[T](self, seconds: float, work: Awaitable[T]) -> T:
        """What `work` comes to, `seconds` from now: the clock moves on meanwhile, but no step reaches that moment
        before `work` is done, so it takes no time on a clock moved only by steps beyond `seconds`, however long."""
        out = asyncio.ensure_future(work)
        held = (self._now + timedelta(seconds=seconds), cast("asyncio.Future[object]", out))
        self._held.append(held)
        try:
            await self.sleep(seconds)
            return await out
        finally:
            self._held.remove(held)
            out.cancel()

    def _until_woken(self) -> float:
        """How many seconds from now the first sleep still waiting on it ends, or infinity while nothing sleeps."""
        return min(((end - self._now).total_seconds() for end, _ in self._sleeping), default=math.inf)

    def _moved(self, seconds: float) -> bool:
        """Moves the clock on by `seconds` at once, ending every sleep that has reached its end; whether any had."""
        self._now += timedelta(seconds=seconds)
        reached = [woken for end, woken in self._sleeping if end <= self._now]
        self._sleeping = [(end, woken) for end, woken in self._sleeping if end > self._now]
        for woken in reached:
            # A sleep given up, as Bubbles gives up a translation past its time limit, has nothing to wake.
            if not woken.done():
                woken.set_result(None)
        return bool(reached)
