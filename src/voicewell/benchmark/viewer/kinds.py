"""Each kind of Error, something a run got wrong that a reader would notice, once: how it is named, and how a word gone wrong so
is told and drawn. The rules that find them are in `errors`; the Viewer's page is given this table."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.scoring import WrongBy

# What a Clause's translation may have wrong with it.
type ClauseErrorKey = Literal["explained", "left_untranslated", "slow"]
# A word shown under another Speaker's Voice is a split when that Voice is one of its own Speaker's two or more.
type ErrorKey = WrongBy | Literal["voice_split"] | ClauseErrorKey


@dataclass(frozen=True)
class WrongWordLook:
    """How a word gone wrong is shown in the Reference: what is `told` of it on a hover, {shown} standing for what was shown
    instead and {voice} for the Voice it was shown under; and its `style`, as React takes it."""

    told: str
    style: Mapping[str, str | float]


@dataclass(frozen=True)
class ErrorKind:
    """One kind of Error: its name, as the Errors are listed; and, of one that is of single words, how such a word looks."""

    name: str
    word: WrongWordLook | None


# In the order Errors at one moment are listed.
ERROR_KINDS: Mapping[ErrorKey, ErrorKind] = {
    "deletion": ErrorKind(
        "Deletions", WrongWordLook("deleted", {"textDecoration": "line-through", "color": "#b33", "opacity": 0.8})
    ),
    "substitution": ErrorKind(
        "Substitutions",
        WrongWordLook(
            'shown as "{shown}"', {"background": "#d93b3b", "color": "#fff", "borderRadius": 3, "padding": "0 2px"}
        ),
    ),
    "speaker_confusion": ErrorKind(
        "Speaker confusion",
        WrongWordLook("shown as {voice}'s", {"background": "#f6d77a", "borderRadius": 3, "padding": "0 2px"}),
    ),
    "voice_split": ErrorKind("Voice split", None),
    "explained": ErrorKind("Haiku explained instead of translating", None),
    "left_untranslated": ErrorKind("Left untranslated", None),
    "slow": ErrorKind("Slow to appear", None),
}
