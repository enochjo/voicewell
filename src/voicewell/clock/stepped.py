"""The stepped clock: the shared clock moved only at once, by exactly as long as asked. The Played table plays a
session on it, so the Bench plays its Test clips on it, and tests use it as the clock's fake. No deployed program loads
it."""

import asyncio
import math
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta


class SteppedClock:
    """A Clock whose time moves only at once, by exactly as long as asked: by each step, and by each sleep unless made
    `moved_only_by_steps`, when a sleep instead waits for steps to reach its end. It can be paused while some work is
    out, so that work takes no time on it. It starts at midnight UTC on 1 January 2026."""

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 1, tzinfo=UTC)
        self._moved_only_by_steps = False
        # Each sleep still waiting for steps to reach its end, with that end.
        self._sleeping: list[tuple[datetime, asyncio.Future[None]]] = []
        # How many pieces of work it is paused for, and, while any is out, what is set once none is.
        self._paused_for = 0
        self._resumed: asyncio.Event | None = None

    @classmethod
    def moved_only_by_steps(cls) -> "SteppedClock":
        """A stepped clock that no sleep moves: only steps do."""
        clock = cls()
        clock._moved_only_by_steps = True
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
        """Moves the clock on by `seconds` at once, ending every sleep that has reached its end; while it is paused,
        once no work it is paused for is out. Whatever it wakes goes on before it returns."""
        while self._resumed is not None:
            await self._resumed.wait()
        if self._moved(seconds):
            await asyncio.sleep(0)

    async def paused_while[T](self, work: Awaitable[T]) -> T:
        """What `work` comes to, the clock paused until it does: no step moves it meanwhile."""
        self._paused_for += 1
        resumed = self._resumed = self._resumed or asyncio.Event()
        try:
            return await work
        finally:
            self._paused_for -= 1
            if not self._paused_for:
                resumed.set()
                self._resumed = None

    def until_woken(self) -> float:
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
