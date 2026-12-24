"""What Bubbles tells whoever watches, beside each BubblesChanged: what it asked of the translator, what came of it, and the
language it told each Bubble to be in."""

from dataclasses import dataclass

from voicewell.session.bubbles.bubble import BubblesChanged
from voicewell.session.bubbles.translator import ToTranslate, Translation


@dataclass(frozen=True)
class LanguageTold:
    """The Bubble beginning with the line `line`, of these `words`, said from `start` to `end` on the session's clock, was told
    to be in `language`, None for one no Phone speaks. Once `kept`, it stays in it whatever is said in it later."""

    line: int
    words: tuple[str, ...]
    start: float
    end: float
    language: str | None
    kept: bool


@dataclass(frozen=True)
class TranslationAsked:
    """The translator was asked for `request`, for a Bubble already `showing` a translation of other words of it, or ""."""

    request: ToTranslate
    showing: str


@dataclass(frozen=True)
class TranslationAnswered:
    """The translator answered `request` with `translation`, after `seconds`."""

    request: ToTranslate
    translation: Translation
    seconds: float


@dataclass(frozen=True)
class TranslationFailed:
    """`request` came to nothing after `seconds`: the Config's time limit passed, `too_late`, or the translator gave no
    translation. Its words wait for the next request."""

    request: ToTranslate
    seconds: float
    too_late: bool


@dataclass(frozen=True)
class TranslationUnseen:
    """Nothing of `translation`, the answer to `request`, was shown: no clause of it was ready, or its Bubble's words had
    changed or were gone."""

    request: ToTranslate
    translation: Translation


type BubbleEvent = (
    BubblesChanged | LanguageTold | TranslationAsked | TranslationAnswered | TranslationFailed | TranslationUnseen
)
