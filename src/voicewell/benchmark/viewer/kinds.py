from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.scoring import WrongBy

type ClauseErrorKey = Literal["explained", "left_untranslated", "slow"]
type ErrorKey = WrongBy | Literal["voice_split"] | ClauseErrorKey


@dataclass(frozen=True)
class WrongWordLook:
    told: str
    style: Mapping[str, str | float]


@dataclass(frozen=True)
class ErrorKind:
    name: str
    word: WrongWordLook | None


def _highlighted(told: str, **colours: str) -> WrongWordLook:
    style: dict[str, str | float] = {**colours, "borderRadius": 3, "padding": "0 2px"}
    return WrongWordLook(told, style)


ERROR_KINDS: Mapping[ErrorKey, ErrorKind] = {
    "deletion": ErrorKind(
        "Deletions", WrongWordLook("deleted", {"textDecoration": "line-through", "color": "#b33", "opacity": 0.8})
    ),
    "substitution": ErrorKind("Substitutions", _highlighted('shown as "{shown}"', background="#d93b3b", color="#fff")),
    "speaker_confusion": ErrorKind("Speaker confusion", _highlighted("shown as {voice}'s", background="#f6d77a")),
    "voice_split": ErrorKind("Voice split", None),
    "explained": ErrorKind("Haiku explained instead of translating", None),
    "left_untranslated": ErrorKind("Left untranslated", None),
    "slow": ErrorKind("Slow to appear", None),
}
