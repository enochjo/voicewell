from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.tasks import first_done, started

__all__ = ["Said", "ToRead", "ToTranslate", "Writer", "answer_to"]

_TIME_LIMIT_SECONDS = 8.0


@dataclass(frozen=True)
class Said:
    voice: int | None
    words: str


@dataclass(frozen=True)
class ToRead:
    language: str
    voice: int | None
    hearings: tuple[str, ...]
    before: tuple[Said, ...]


@dataclass(frozen=True)
class ToTranslate:
    into: str
    said: Said
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]


class Writer(Protocol):
    @property
    def used(self) -> HaikuUse: ...

    async def readings(self, request: ToRead) -> tuple[str, ...] | None: ...

    async def translated(self, request: ToTranslate) -> str | None: ...


async def answer_to[Answer](
    asked: Coroutine[object, object, Answer], clock: Clock, *, if_late: Callable[[], None]
) -> Answer:
    answer = started(asked)
    try:
        await first_done(answer, clock.sleep(_TIME_LIMIT_SECONDS))
        if not answer.done():
            if_late()
        return await answer
    finally:
        answer.cancel()
