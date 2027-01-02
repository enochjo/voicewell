import asyncio
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import IntEnum, auto

from voicewell.session.listener.speech_models import Does
from voicewell.shared.clock import Clock


class Job(IntEnum):
    FINISH_WHAT_WAS_SAID = auto()
    TELL_WHO_TALKS = auto()
    UPDATE_LIVE_WORDS = auto()


_GIVES_WAY_AT_MOST: Mapping[Job, timedelta] = {
    Job.FINISH_WHAT_WAS_SAID: timedelta(0),
    Job.TELL_WHO_TALKS: timedelta(seconds=0.1),
    Job.UPDATE_LIVE_WORDS: timedelta(seconds=2),
}


@dataclass(frozen=True)
class _Asked:
    job: Job
    at: datetime


@dataclass(frozen=True, eq=False)
class _Step:
    of: _Asked
    may_begin: asyncio.Event


class GpuJobs:
    def __init__(self, does: Does, clock: Clock) -> None:
        self._does = does
        self._clock = clock
        self._order = _Order()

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
        step = self._order.to_begin(self._clock.now())
        if step is not None:
            step.may_begin.set()


@dataclass(frozen=True)
class _StepByStep:
    jobs: GpuJobs
    asked: _Asked

    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await self.jobs.step(self.asked, work, on)


class _Order:
    def __init__(self) -> None:
        self._waiting = list[_Step]()
        self._under_way: _Step | None = None

    def waits(self, step: _Step) -> None:
        self._waiting.append(step)

    def over(self, step: _Step) -> None:
        if step is self._under_way:
            self._under_way = None
        else:
            self._waiting.remove(step)

    def to_begin(self, now: datetime) -> _Step | None:
        def importance(step: _Step) -> Job:
            return min(Job) if now - step.of.at >= _GIVES_WAY_AT_MOST[step.of.job] else step.of.job

        if self._under_way is not None or not self._waiting:
            return None
        self._under_way = min(self._waiting, key=importance)
        self._waiting.remove(self._under_way)
        return self._under_way
