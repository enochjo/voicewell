import asyncio
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import IntEnum, auto

from voicewell.session.listener.speech_models import Does
from voicewell.shared.clock import Clock

_WAITS_AT_MOST = timedelta(seconds=0.5)


class Job(IntEnum):
    FINISH_WHAT_WAS_SAID = auto()
    TELL_WHO_TALKS = auto()
    UPDATE_LIVE_WORDS = auto()


@dataclass(frozen=True)
class GpuThreads:
    count: int
    does: Does


@dataclass(frozen=True)
class _Asked:
    job: Job
    at: datetime


@dataclass(frozen=True, eq=False)
class _Step:
    of: _Asked
    may_begin: asyncio.Event


class GpuJobs:
    def __init__(self, threads: GpuThreads, clock: Clock) -> None:
        self._does = threads.does
        self._clock = clock
        self._order = _Order(at_once=threads.count)

    def one(self, job: Job) -> Does:
        return _StepByStep(self, _Asked(job, self._clock.now()))

    async def step[A, B](self, of: _Asked, work: Callable[[A], B], on: A) -> B:
        with self._in_turn(_Step(of, asyncio.Event())) as may_begin:
            await may_begin.wait()
            return await self._does(work, on)

    @contextmanager
    def _in_turn(self, step: _Step) -> Generator[asyncio.Event]:
        self._order.waits(step)
        self._begin_once_all_have_asked()
        try:
            yield step.may_begin
        finally:
            self._order.over(step)
            self._begin_once_all_have_asked()

    def _begin_once_all_have_asked(self) -> None:
        asyncio.get_running_loop().call_soon(self._begin)

    def _begin(self) -> None:
        for step in self._order.to_begin(self._clock.now()):
            step.may_begin.set()


@dataclass(frozen=True)
class _StepByStep:
    jobs: GpuJobs
    asked: _Asked

    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await self.jobs.step(self.asked, work, on)


class _Order:
    def __init__(self, *, at_once: int) -> None:
        self._at_once = at_once
        self._waiting = list[_Step]()
        self._under_way = list[_Step]()

    def waits(self, step: _Step) -> None:
        self._waiting.append(step)

    def over(self, step: _Step) -> None:
        (self._waiting if step in self._waiting else self._under_way).remove(step)

    def to_begin(self, now: datetime) -> Sequence[_Step]:
        def importance(step: _Step) -> Job:
            return min(Job) if now - step.of.at >= _WAITS_AT_MOST else step.of.job

        self._waiting.sort(key=importance)
        free = self._at_once - len(self._under_way)
        begun, self._waiting = self._waiting[:free], self._waiting[free:]
        self._under_way += begun
        return begun
