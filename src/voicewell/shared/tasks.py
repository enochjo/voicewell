import asyncio
import logging
from collections.abc import Awaitable, Collection, Coroutine

__all__ = ["first_done", "started", "stopped"]

log = logging.getLogger(__name__)

_running: set[asyncio.Task[object]] = set()


def started[T](work: Coroutine[object, object, T]) -> asyncio.Task[T]:
    task = asyncio.create_task(work)
    _running.add(task)
    task.add_done_callback(_over)
    return task


def _over(task: asyncio.Task[object]) -> None:
    _running.discard(task)
    if not task.cancelled() and (failure := task.exception()) is not None:
        log.error("A background task failed", exc_info=failure)


async def first_done(*waits: Awaitable[object]) -> None:
    given = [wait for wait in waits if isinstance(wait, asyncio.Future)]
    own = [started(wait) for wait in waits if isinstance(wait, Coroutine)]
    try:
        await asyncio.wait([*given, *own], return_when=asyncio.FIRST_COMPLETED)
    finally:
        for wait in own:
            wait.cancel()


async def stopped(tasks: Collection[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    ends = await asyncio.gather(*tasks, return_exceptions=True)
    if failures := [end for end in ends if isinstance(end, Exception)]:
        raise ExceptionGroup("Tasks had failed before they were stopped", failures)
