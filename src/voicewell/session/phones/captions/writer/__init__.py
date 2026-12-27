from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import HaikuUse

__all__ = ["Said", "ToWrite", "Writer"]


@dataclass(frozen=True)
class Said:
    voice: int
    text: str


@dataclass(frozen=True)
class ToWrite:
    language: str
    voice: int
    hearings: tuple[str, ...]
    before: tuple[Said, ...]


class Writer(Protocol):
    @property
    def used(self) -> HaikuUse: ...

    async def write(self, request: ToWrite) -> str | None: ...
