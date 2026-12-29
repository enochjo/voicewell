import asyncio
import math
from collections.abc import Awaitable, Callable
from contextvars import Context
from datetime import UTC, datetime, timedelta
from typing import override

_BEGAN = datetime(2026, 1, 1, tzinfo=UTC)


class SteppedClock:
    def __init__(self) -> None:
        self._now = _BEGAN
        self._settling = False
        self._sleeping: list[tuple[datetime, asyncio.Event]] = []

    @classmethod
    def settling(cls) -> "SteppedClock":
        clock = cls()
        clock._settling = True
        return clock

    def now(self) -> datetime:
        return self._now

    def elapsed(self) -> float:
        return (self._now - _BEGAN).total_seconds()

    async def sleep(self, seconds: float) -> None:
        if not self._settling:
            self._move(seconds)
            return
        woken = asyncio.Event()
        self._sleeping.append((self._now + timedelta(seconds=seconds), woken))
        self._move(0)
        await woken.wait()

    async def run_on(self, seconds: float) -> None:
        until = self._now + timedelta(seconds=seconds)
        await self._settle()
        while (left := (until - self._now).total_seconds()) > 0:
            await self._step(min(left, self._until_woken()))

    async def run_until[T](self, done: Awaitable[T]) -> T:
        waiting = asyncio.ensure_future(done)
        await self._settle()
        while not waiting.done():
            assert self._sleeping, "nothing sleeps on the clock, so what is waited for would never come"
            await self._step(self._until_woken())
        return await waiting

    async def _step(self, seconds: float) -> None:
        await self._settle()
        self._move(seconds)
        await self._settle()

    async def _settle(self) -> None:
        loop = asyncio.get_running_loop()
        assert isinstance(loop, SettlingLoop), (
            "a clock that settles runs under asyncio.run(…, loop_factory=SettlingLoop)"
        )
        await loop.idle()

    def _until_woken(self) -> float:
        return min(((end - self._now).total_seconds() for end, _ in self._sleeping), default=math.inf)

    def _move(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)
        reached = [woken for end, woken in self._sleeping if end <= self._now]
        self._sleeping = [(end, woken) for end, woken in self._sleeping if end > self._now]
        for woken in reached:
            woken.set()


class SettlingLoop(asyncio.SelectorEventLoop):
    def __init__(self) -> None:
        self._asked_to_run = 0
        super().__init__()

    @override
    def call_soon[*Given](
        self, callback: Callable[[*Given], object], *args: *Given, context: Context | None = None
    ) -> asyncio.Handle:
        self._asked_to_run += 1
        return super().call_soon(callback, *args, context=context)

    async def idle(self) -> None:
        asked_before = -1
        while self._asked_to_run != asked_before + 1:
            asked_before = self._asked_to_run
            await asyncio.sleep(0)
