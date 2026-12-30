import asyncio
import logging
from collections.abc import Awaitable, Callable, Collection, Coroutine, Sequence
from dataclasses import dataclass
from datetime import timedelta

__all__ = [
    "Failed",
    "OutOfTime",
    "WentWrong",
    "Work",
    "each_answer",
    "every_one_done",
    "first_done",
    "started",
    "stopped",
    "tried",
    "within",
]

log = logging.getLogger(__name__)

_running: set[asyncio.Task[object]] = set()


class WentWrong:
    pass


@dataclass(frozen=True)
class Failed(WentWrong):
    pass


@dataclass(frozen=True)
class OutOfTime(WentWrong):
    pass


def started[T](work: Coroutine[object, object, T]) -> asyncio.Task[T]:
    task = asyncio.create_task(work)
    _running.add(task)
    task.add_done_callback(_over)
    return task


def _over(task: asyncio.Task[object]) -> None:
    _running.discard(task)
    if not task.cancelled() and (failure := task.exception()) is not None:
        log.error("A background task failed", exc_info=failure)


async def tried[T](work: Awaitable[T], *, if_it_fails: str) -> T | Failed:
    try:
        return await work
    except Exception:
        log.exception("%s", if_it_fails)
        return Failed()


async def within[T](work: Awaitable[T], lasts: timedelta | None) -> T | OutOfTime:
    try:
        return await asyncio.wait_for(work, None if lasts is None else lasts.total_seconds())
    except TimeoutError:
        return OutOfTime()


class Work:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()
        self._failed: set[asyncio.Task[None]] = set()

    def start(self, work: Coroutine[object, object, None]) -> Callable[[], object]:
        task = started(work)
        self._tasks.add(task)
        task.add_done_callback(self._over)
        return task.cancel

    def _over(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self._failed.add(task)

    def stop(self) -> None:
        for task in self._tasks:
            task.cancel()

    async def done(self) -> None:
        while self._tasks:
            await asyncio.wait(self._tasks)

    async def stopped(self) -> None:
        await stopped([*self._tasks, *self._failed])


async def first_done(*waits: Awaitable[object]) -> None:
    given = [wait for wait in waits if isinstance(wait, asyncio.Future)]
    own = [started(wait) for wait in waits if isinstance(wait, Coroutine)]
    try:
        await asyncio.wait([*given, *own], return_when=asyncio.FIRST_COMPLETED)
    finally:
        for wait in own:
            wait.cancel()


async def every_one_done(*works: Awaitable[None]) -> None:
    ends = await asyncio.gather(*works, return_exceptions=True)
    if failures := [end for end in ends if isinstance(end, Exception)]:
        raise ExceptionGroup("Some of the work failed, and all of it has ended", failures)


async def each_answer[T](*works: Coroutine[object, object, T] | asyncio.Task[T]) -> Sequence[T]:
    tasks = [work if isinstance(work, asyncio.Task) else started(work) for work in works]
    try:
        if tasks:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
        return [task.result() for task in tasks if task.done()]
    finally:
        for task in tasks:
            task.cancel()


async def stopped(tasks: Collection[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    await every_one_done(*tasks)
