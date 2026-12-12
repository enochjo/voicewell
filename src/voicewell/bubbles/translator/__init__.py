"""The translator's port: the one way Bubbles has speech translated. Its fake and its adapter sit beside
it."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from voicewell.hearing import DROWNED_WORD, DrownedWord

__all__ = [
    "Guess",
    "MeetingLine",
    "Said",
    "SaidWord",
    "ToGuess",
    "ToTranslate",
    "Translation",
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
    """One stretch of the meeting so far: the Temporary voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; its `spoken` words, as heard; and their translation into the Reading
    language asked for, `translated`, as the translator gave it, empty while none has arrived."""

    voice: int | None
    spoken: tuple[SaidWord, ...]
    translated: str


@dataclass(frozen=True)
class ToTranslate:
    """One voice's unfinished speech, to translate into `reading_language`, an ISO 639-3 and ISO 15924 code such as
    "kor_Hang", keeping each Drowned word in its place. `meeting` is the meeting before it, oldest first, and
    `on_screen` the translation of this speech already shown, to keep unless it is clearly wrong."""

    speech: tuple[SaidWord, ...]
    reading_language: str
    meeting: tuple[MeetingLine, ...]
    on_screen: str


@dataclass(frozen=True)
class Said:
    """One stretch of the meeting, as shown: the Temporary voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; and its `spoken` words, as heard."""

    voice: int | None
    spoken: tuple[SaidWord, ...]


@dataclass(frozen=True)
class ToGuess:
    """One voice's finished speech, `speech`, of the Temporary voice `voice`, its words as shown, in the order said,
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
class Translation:
    """A translation of some speech: its translated `text`, each word followed by one space but the last, which keeps
    each Drowned word of the speech, in order, as a word of its own written DROWNED_WORD; and what translating it
    cost, in US `cents`."""

    text: str
    cents: float


class Translator(Protocol):
    """Translates speech into any Reading language, the same way for every one, and guesses the Drowned words of
    finished speech, through the one connection, knowing nothing of when its answers are shown, or how."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        """The translation of `asked`, keeping each of its Drowned words as Translation says, or None, no answer, when
        translating it fails for any reason, one keeping them so among them; it never raises."""
        ...

    async def guess(self, asked: ToGuess) -> Guess | None:
        """A guess of each Drowned word of `asked` not yet guessed, or None, no answer, when guessing fails for any
        reason, or gives other than one answer for each; it never raises."""
        ...
