"""Recorded hearings: replaying a Test clip from its hearing, read as heard or translated, the Hearings shelf, and
remaking hearings on a rented GPU."""

from voicewell.bench.hearings.hearings_shelf import HearingsShelf, KeptHearing
from voicewell.bench.hearings.replaying import (
    PlayedBack,
    QuickLookHearings,
)
from voicewell.bench.hearings.translating import (
    AS_HEARD,
    KOREAN,
    AsHeard,
    Guessing,
    ReadingOneClip,
    Translating,
    stop_unless_the_translator_answers,
    in_korean,
)

__all__ = [
    "AS_HEARD",
    "KOREAN",
    "AsHeard",
    "Guessing",
    "ReadingOneClip",
    "HearingsShelf",
    "KeptHearing",
    "PlayedBack",
    "QuickLookHearings",
    "Translating",
    "stop_unless_the_translator_answers",
    "in_korean",
]
