import asyncio
from collections.abc import AsyncGenerator, Callable, Generator
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from enum import IntEnum, auto
from typing import Self

import torch

from voicewell.session.listener.speech_models import Does

_WAITS_AT_MOST_SECONDS = 0.5


class Job(IntEnum):
    FINISH_WHAT_WAS_SAID = auto()
    TELL_WHO_TALKS = auto()
    UPDATE_LIVE_WORDS = auto()


@dataclass(frozen=True)
class GpuJobs:
    does: Does
    unfinished: "_UnfinishedJobs"

    @classmethod
    def at_once(cls, most: int) -> Self:
        return cls(_InThreads(ThreadPoolExecutor(max_workers=most)), _UnfinishedJobs(at_once=most))

    @asynccontextmanager
    async def in_turn(self, job: Job) -> AsyncGenerator[None]:
        with self.unfinished.one_more(job) as may_begin:
            await may_begin.wait()
            yield


@dataclass(frozen=True)
class _InThreads:
    threads: Executor

    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, torch.inference_mode()(work), on)


@dataclass(frozen=True, eq=False)
class _Unfinished:
    job: Job
    may_begin: asyncio.Event


class _UnfinishedJobs:
    def __init__(self, *, at_once: int) -> None:
        self._at_once = at_once
        self._unfinished = list[_Unfinished]()

    @contextmanager
    def one_more(self, job: Job) -> Generator[asyncio.Event]:
        asked = _Unfinished(job, asyncio.Event())
        self._unfinished.append(asked)
        loop = asyncio.get_running_loop()
        once_all_asked_for_now_are_known = loop.call_soon
        once_all_asked_for_now_are_known(self._let_begin)
        waited_enough = loop.call_later(_WAITS_AT_MOST_SECONDS, asked.may_begin.set)
        try:
            yield asked.may_begin
        finally:
            waited_enough.cancel()
            self._unfinished.remove(asked)
            self._let_begin()

    def _let_begin(self) -> None:
        for each in self._unfinished:
            if sum(other.job < each.job for other in self._unfinished) < self._at_once:
                each.may_begin.set()
