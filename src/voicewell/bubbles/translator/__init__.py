"""The translator's port: the one way Bubbles has speech translated. Its fake, its adapter and its Replay, for the
Benchmark, sit beside it."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from voicewell.hearing import DROWNED_WORD, DrownedWord

__all__ = [
    "TranslatorRequest",
    "Clause",
    "Guess",
    "GuessToTranslate",
    "MeetingLine",
    "Said",
    "SaidWord",
    "ToGuess",
    "ToTranslate",
    "Translation",
    "TranslatedGuess",
    "Translator",
    "as_translated",
]

# One word as said: its spelling, as heard, or a Drowned word, with its Guessed word once guessed.
type SaidWord = str | DrownedWord


def as_translated(words: Iterable[SaidWord]) -> str:
    """`words` as speech to translate, and as its translation keeps them: one space between words, each Drowned word a
    "…", guessed or not, so a guess never changes a translation already shown."""
    return " ".join(DROWNED_WORD if isinstance(word, DrownedWord) else word for word in words)


@dataclass(frozen=True)
class MeetingLine:
    """One stretch of the meeting so far: the Voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; its `words`, as heard; and their translation into the Target
    language asked for, `translated`, as the translator gave it, empty while none has arrived."""

    voice: int | None
    words: tuple[SaidWord, ...]
    translated: str


@dataclass(frozen=True)
class ToTranslate:
    """One voice's speech, each word one of the speech model's timed words, said in `source_language`, to translate
    into `target_language`, each an ISO 639-3 and ISO 15924 code such as "kor_Hang", keeping each Drowned word in its
    place. More of it may follow unless `finished`. `meeting` is the meeting around it, oldest first, this voice's
    speech before it included."""

    speech: tuple[SaidWord, ...]
    source_language: str
    target_language: str
    meeting: tuple[MeetingLine, ...]
    finished: bool


@dataclass(frozen=True)
class Said:
    """One stretch of the meeting, as shown: the Voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; and its `words`, as heard."""

    voice: int | None
    words: tuple[SaidWord, ...]


@dataclass(frozen=True)
class ToGuess:
    """One voice's finished speech, `speech`, of the Voice `voice`, its words as shown, in the order said,
    each Drowned word not yet guessed one to guess; with the latest stretch of the meeting before it, `meeting`,
    and what was said in the stretch after it, `after`, each oldest first."""

    voice: int | None
    speech: tuple[SaidWord, ...]
    meeting: tuple[Said, ...]
    after: tuple[Said, ...]


@dataclass(frozen=True)
class Guess:
    """A guess of each Drowned word not yet guessed of some speech, `words`, in the order said: the one word likeliest
    said there, or None where nothing was likeliest said; and what the guessing cost, in US `cents`."""

    words: tuple[str | None, ...]
    cents: float


@dataclass(frozen=True)
class Clause:
    """One clause of a translation: the number of its speech's last word, `last_word`, counting from 1, and its `text`,
    a finished clause with its own ending, each word followed by one space but the last, each Drowned word of its speech
    a word of its own written DROWNED_WORD."""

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


@dataclass(frozen=True)
class GuessToTranslate:
    """The Guessed word of the Drowned word at `place` in `speech`, one clause of speech as said, to put into
    `target_language`, where `translated`, that clause's translation, keeps one DROWNED_WORD for each of its Drowned
    words, in the order said."""

    speech: tuple[SaidWord, ...]
    place: int
    translated: str
    target_language: str


@dataclass(frozen=True)
class TranslatedGuess:
    """A Guessed word put into a Target language, `word`, one word; and what that cost, in US `cents`."""

    word: str
    cents: float


# Every kind of request a translator answers: a Translation request, a guess, or a Guessed word to put into a
# Target language.
type TranslatorRequest = ToTranslate | ToGuess | GuessToTranslate


class Translator(Protocol):
    """Translates speech into any Target language clause by clause, the same way for every one, guesses the Drowned
    words of finished speech, and puts a Guessed word into a Target language, through the one connection, knowing
    nothing of when its answers are shown, or how."""

    async def translate(self, request: ToTranslate) -> Translation | None:
        """The translation of `request`, clause by clause, or None, no answer, when translating it fails for any reason;
        it never raises."""
        ...

    async def guess(self, request: ToGuess) -> Guess | None:
        """A guess of each Drowned word of `request` not yet guessed, or None, no answer, when guessing fails for any
        reason, or gives other than one answer for each; it never raises."""
        ...

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        """The Guessed word of `request` in its Target language, as it fills that clause's translation, or None, no
        answer, when that fails for any reason or gives other than one word; it never raises."""
        ...
