"""The translator's port: the one way Bubbles has speech translated (ADR 121). Its fake and its adapter sit beside
it."""

from dataclasses import dataclass
from typing import Protocol

__all__ = ["MeetingLine", "ToTranslate", "Translation", "Translator"]


@dataclass(frozen=True)
class MeetingLine:
    """One stretch of the meeting so far: the Temporary voice that said it, `voice`, by its number, a code that is
    never a name, or None while that isn't known; its `spoken` words, as heard; and their translation into the Reading
    language asked for, `translated`, empty while none has arrived."""

    voice: int | None
    spoken: str
    translated: str


@dataclass(frozen=True)
class ToTranslate:
    """One voice's unfinished speech, `speech`, its words as heard, those that may still change among them, to
    translate into `reading_language`, written as its ISO 639-3 code and its script's ISO 15924 code, such as
    "kor_Hang"; with the meeting before it, `meeting`, oldest first, and the translation of this speech already
    shown, `on_screen`, to keep unless it is clearly wrong (ADR 121)."""

    speech: str
    reading_language: str
    meeting: tuple[MeetingLine, ...]
    on_screen: str


@dataclass(frozen=True)
class Translation:
    """A translation of some speech: its translated `text`, and whether the speech `ended` where what was said
    naturally ends."""

    text: str
    ended: bool


class Translator(Protocol):
    """Translates speech into any Reading language, the same way for every one, knowing nothing of when its answers
    are shown, or how."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        """The translation of `asked`, or None, no answer, when translating it fails for any reason; it never raises."""
        ...
