from dataclasses import dataclass

from voicewell.session.bubbles.bubble import BubblesChanged, BubblesCorrected
from voicewell.session.bubbles.translator import ToTranslate, Translation


@dataclass(frozen=True)
class LanguageTold:
    line: int
    words: tuple[str, ...]
    start: float
    end: float
    language: str | None
    kept: bool


@dataclass(frozen=True)
class TranslationAsked:
    request: ToTranslate
    showing: str


@dataclass(frozen=True)
class TranslationAnswered:
    request: ToTranslate
    translation: Translation
    seconds: float


@dataclass(frozen=True)
class TranslationFailed:
    request: ToTranslate
    seconds: float
    time_limit_seconds: float
    too_late: bool


@dataclass(frozen=True)
class TranslationUnseen:
    request: ToTranslate
    translation: Translation


type BubbleEvent = (
    BubblesChanged
    | BubblesCorrected
    | LanguageTold
    | TranslationAsked
    | TranslationAnswered
    | TranslationFailed
    | TranslationUnseen
)
