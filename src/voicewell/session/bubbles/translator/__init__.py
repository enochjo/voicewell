"""The translator's port: the one way Bubbles has speech translated. Its fake, its adapter and its Replay, for the
Benchmark, sit beside it."""

from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.anthropic import TokensUsed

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
    """One stretch of the meeting so far: the Voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; its `words`, as heard; and their translation into the Target
    language asked for, `translated`, as the translator gave it, empty while none has arrived."""

    voice: int | None
    words: tuple[str, ...]
    translated: str


@dataclass(frozen=True)
class ToTranslate:
    """One voice's speech, each word one of the speech model's timed words, said in `source_language`, to translate
    into `target_language`, each an ISO 639-3 and ISO 15924 code such as "kor_Hang". More of it may follow unless
    `finished`. `meeting` is the meeting around it, oldest first, this voice's speech before it included."""

    speech: tuple[str, ...]
    source_language: str
    target_language: str
    meeting: tuple[MeetingLine, ...]
    finished: bool


@dataclass(frozen=True)
class Clause:
    """One clause of a translation: the number of its speech's last word, `last_word`, counting from 1, and its `text`,
    a finished clause with its own ending, each word followed by one space but the last."""

    last_word: int
    text: str


@dataclass(frozen=True)
class Translation:
    """A translation of some speech, as its `clauses` in the order said, though they may not follow on or cover every
    word; and what translating it cost, in US `cents`."""

    clauses: tuple[Clause, ...]
    cents: float

    @property
    def text(self) -> str:
        """The whole translation, its clauses in order, each followed by one space but the last."""
        return " ".join(clause.text for clause in self.clauses)


class Translator(Protocol):
    """Translates speech into any Target language clause by clause, the same way for every one, through the one
    connection, knowing nothing of when its answers are shown, or how."""

    async def translate(self, request: ToTranslate) -> Translation | None:
        """The translation of `request`, clause by clause, or None, no answer, when translating it fails for any reason;
        it never raises."""
        ...


class MeteredTranslator(Translator, Protocol):
    """A Translator that also keeps every token Anthropic charged it for, which its session's Host pays."""

    @property
    def used(self) -> TokensUsed:
        """Every token Anthropic has charged this translator for so far."""
        ...
