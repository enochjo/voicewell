from dataclasses import dataclass
from typing import Literal

from voicewell.session.ids import TurnId
from voicewell.shared.languages import LanguageCode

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
    turn: TurnId
    words: str


@dataclass(frozen=True)
class JudgingOf:
    turn: TurnId
    words: str


@dataclass(frozen=True)
class TranslationOf:
    turn: TurnId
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
    turn: TurnId
    words: str


@dataclass(frozen=True)
class Settles:
    turn: TurnId
    words: str


@dataclass(frozen=True)
class SettlesWithMore:
    turn: TurnId
    words: str


@dataclass(frozen=True)
class Goes:
    turn: TurnId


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
    | SettlesWithMore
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
