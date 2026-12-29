from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import HaikuUse

__all__ = ["Said", "ToRead", "ToTranslate", "Writer"]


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
