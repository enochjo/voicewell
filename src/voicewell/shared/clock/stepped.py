"""The stepped clock: the shared clock moved only at once, by exactly as long as asked. The Played table plays a
session on it, so the Benchmark plays its Clips on it, and tests use it as the clock's fake. No deployed program loads
it."""

import asyncio
import math
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import cast


class SteppedClock:
    """A Clock whose time moves only at once, by exactly as long as asked: by each sleep, unless it is `settling`. It starts at
    midnight UTC on 1 January 2026."""

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 1, tzinfo=UTC)
        self._settling = False
        # Each sleep still waiting for the clock to reach its end, with that end.
        self._sleeping: list[tuple[datetime, asyncio.Event]] = []
        # Each piece of work out that the clock may not reach the moment beside it before it is done.
        self._held: list[tuple[datetime, asyncio.Future[object]]] = []

    @classmethod
    def settling(cls) -> "SteppedClock":
        """A stepped clock that no sleep moves, only `run_on` and `run_until`, the only clock run on its loop. It moves once
        nothing due on the loop is left, so what it wakes finds the same however long real work took."""
        clock = cls()
        clock._settling = True
        return clock

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        if not self._settling:
            self._move(seconds)
            return
        woken = asyncio.Event()
        self._sleeping.append((self._now + timedelta(seconds=seconds), woken))
        self._move(0)
        await woken.wait()

    async def run_on(self, seconds: float) -> None:
        """Moves the clock on by `seconds`, stopping on the way at each moment a sleep ends, and lets all then due be done."""
        until = self._now + timedelta(seconds=seconds)
        await self._settle(0)
        while (left := (until - self._now).total_seconds()) > 0:
            await self._step(min(left, self._until_woken()))

    async def run_until[T](self, done: Awaitable[T]) -> T:
        """What `done` comes to, the clock moving on from each sleep's end to the next until then."""
        waiting = asyncio.ensure_future(done)
        await self._settle(0)
        while not waiting.done():
            assert self._sleeping, "nothing sleeps on the clock, so what is waited for would never come"
            await self._step(self._until_woken())
        return await waiting

    async def done_after[T](self, seconds: float, work: Awaitable[T]) -> T:
        """What `work` comes to, `seconds` from now: the clock moves on meanwhile, but never reaches that moment
        before `work` is done, so on a settling clock it takes `seconds`, however long it really took."""
        out = asyncio.ensure_future(work)
        held = (self._now + timedelta(seconds=seconds), cast("asyncio.Future[object]", out))
        self._held.append(held)
        try:
            await self.sleep(seconds)
            return await out
        finally:
            self._held.remove(held)
            out.cancel()

    async def _step(self, seconds: float) -> None:
        """Moves the clock on by `seconds`, once no work held back from that moment is out, and lets all it wakes be done."""
        await self._settle(seconds)
        self._move(seconds)
        await self._settle(0)

    async def _settle(self, seconds: float) -> None:
        """Lets all due on the loop be done, and all work held back from the moment `seconds` from now."""
        reaching = self._now + timedelta(seconds=seconds)
        loop = asyncio.get_running_loop()
        while True:
            if out := [work for end, work in self._held if end <= reaching and not work.done()]:
                await asyncio.wait(out)
            # The loop's queue of what is due, which asyncio keeps to itself.
            elif loop._ready:  # type: ignore[attr-defined]  # noqa: SLF001 - asyncio offers no such queue
                await asyncio.sleep(0)
            else:
                return

    def _until_woken(self) -> float:
        """How many seconds from now the first sleep still waiting on it ends, or infinity while nothing sleeps."""
        return min(((end - self._now).total_seconds() for end, _ in self._sleeping), default=math.inf)

    def _move(self, seconds: float) -> None:
        """Moves the clock on by `seconds` at once, ending every sleep that has reached its end."""
        self._now += timedelta(seconds=seconds)
        reached = [woken for end, woken in self._sleeping if end <= self._now]
        self._sleeping = [(end, woken) for end, woken in self._sleeping if end > self._now]
        for woken in reached:
            woken.set()
