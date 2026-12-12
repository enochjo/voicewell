"""Recorded hearings: replaying a Test clip from its hearing, read as heard or translated, the Hearings shelf, and
remaking hearings on a rented GPU."""

from voicewell.bench.hearings.hearings_shelf import HearingsShelf, KeptHearing
from voicewell.bench.hearings.replaying import (
    PlayedBack,
    TestClipHearings,
)
from voicewell.bench.hearings.translating import (
    AS_HEARD,
    KOREAN,
    LANGUAGES,
    AsHeard,
    Guessing,
    Language,
    ReadingOneClip,
    Translating,
    stop_unless_the_translator_answers,
    in_korean,
)

__all__ = [
    "AS_HEARD",
    "KOREAN",
    "LANGUAGES",
    "AsHeard",
    "Guessing",
    "Language",
    "ReadingOneClip",
    "HearingsShelf",
    "KeptHearing",
    "PlayedBack",
    "TestClipHearings",
    "Translating",
    "stop_unless_the_translator_answers",
    "in_korean",
]
