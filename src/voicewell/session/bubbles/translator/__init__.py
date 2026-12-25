from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import HaikuUse

__all__ = [
    "Clause",
    "MeetingLine",
    "MeteredTranslator",
    "ToTranslate",
    "Translation",
    "Translator",
]


@dataclass(frozen=True)
class MeetingLine:
    voice: int | None
    words: tuple[str, ...]
    translated: str


@dataclass(frozen=True)
class ToTranslate:
    speech: tuple[str, ...]
    source_language: str
    target_language: str
    meeting: tuple[MeetingLine, ...]
    finished: bool


@dataclass(frozen=True)
class Clause:
    last_word: int
    text: str


@dataclass(frozen=True)
class Translation:
    clauses: tuple[Clause, ...]

    @property
    def text(self) -> str:
        return " ".join(clause.text for clause in self.clauses)


class Translator(Protocol):
    async def translate(self, request: ToTranslate) -> Translation | None: ...


class MeteredTranslator(Translator, Protocol):
    @property
    def used(self) -> HaikuUse: ...
