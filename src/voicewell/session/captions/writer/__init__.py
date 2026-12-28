from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import HaikuUse

__all__ = ["Said", "ToWrite", "Writer", "Written"]


@dataclass(frozen=True)
class Said:
    voice: int | None
    words: str


@dataclass(frozen=True)
class ToWrite:
    language: str
    voice: int | None
    best_hearing: str
    other_hearings: tuple[str, ...]
    before: tuple[Said, ...]


@dataclass(frozen=True)
class Written:
    english: str
    caption: str


class Writer(Protocol):
    @property
    def used(self) -> HaikuUse: ...

    async def write(self, request: ToWrite) -> Written | None: ...
