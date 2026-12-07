"""Playing a Test clip set back from its Recorded hearings, for stages 2 and 3 (ADR 152); see README.md."""

from voicewell.bench.replay.hearings_shelf import HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replay.replay import BENCH, ROOM_PHONES, Here, PlayedBack, Unheard, replay, the_runs_group
from voicewell.bench.replay.a_test_clip_set import TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.replay.translating import (
    AS_HEARD,
    KOREAN,
    AsHeard,
    Translated,
    Translating,
    TranslatingWithReferences,
    check,
    with_references,
)
from voicewell.bench.replay.turns import TurnToPlay, taking

__all__ = [
    "AS_HEARD",
    "BENCH",
    "KOREAN",
    "ROOM_PHONES",
    "AsHeard",
    "HearingsShelf",
    "Here",
    "KeptHearing",
    "PlayedBack",
    "TestClip",
    "TestClipSet",
    "Translated",
    "Translating",
    "TranslatingWithReferences",
    "TurnToPlay",
    "Unheard",
    "WayOfHearing",
    "check",
    "open_test_clip_set",
    "replay",
    "taking",
    "the_runs_group",
    "with_references",
]
