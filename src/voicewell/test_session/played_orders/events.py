from dataclasses import dataclass
from typing import Literal

from voicewell.session.ids import PhraseId, TurnId
from voicewell.shared.languages import LanguageCode, SpokenLanguage

SPOKEN: SpokenLanguage = "eng_Latn"

type How = Literal[
    "confirms the words",
    "finds other words",
    "finds no words",
    "is judged",
    "is translated",
    "is kept",
    "was renamed elsewhere",
    "is forgotten",
    "fails",
]


@dataclass(frozen=True)
class ReadingOf:
    phrase: PhraseId
    words: str


@dataclass(frozen=True)
class JudgingOf:
    phrase: PhraseId
    words: str


@dataclass(frozen=True)
class TranslationOf:
    words: str
    into: LanguageCode


@dataclass(frozen=True)
class KeepingOf:
    name: str


@dataclass(frozen=True)
class Forgetting:
    pass


type Question = ReadingOf | JudgingOf | TranslationOf | KeepingOf | Forgetting


@dataclass(frozen=True)
class IsSaid:
    phrase: PhraseId
    words: str
    carries_on: PhraseId | None = None


@dataclass(frozen=True)
class Settles:
    phrase: PhraseId
    words: str
    carries_on: PhraseId | None = None
    seconds: float = 1.0
    language: SpokenLanguage = SPOKEN
    or_else: SpokenLanguage | None = None


@dataclass(frozen=True)
class Goes:
    phrase: PhraseId


@dataclass(frozen=True)
class IsAnswered:
    question: Question
    how: How
    asked_ago: float
    asked_alike_before: int


@dataclass(frozen=True)
class TimePasses:
    seconds: float


@dataclass(frozen=True)
class CreditsAre:
    low: bool


@dataclass(frozen=True)
class FrontDeskEndsIt:
    pass


@dataclass(frozen=True)
class Arrives:
    phone: str


@dataclass(frozen=True)
class Leaves:
    phone: str


@dataclass(frozen=True)
class Chooses:
    phone: str
    language: LanguageCode


@dataclass(frozen=True)
class Names:
    phone: str
    turn: TurnId
    name: str
    remember: bool


@dataclass(frozen=True)
class EndsIt:
    phone: str


type Event = (
    IsSaid
    | Settles
    | Goes
    | IsAnswered
    | TimePasses
    | CreditsAre
    | FrontDeskEndsIt
    | Arrives
    | Leaves
    | Chooses
    | Names
    | EndsIt
)
