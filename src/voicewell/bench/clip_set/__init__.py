"""The Test clip set and the Scenarios: composing, keeping and opening a set."""

from voicewell.bench.clip_set.composing import compose
from voicewell.bench.clip_set.definitions import SHORT_REPLY_SECONDS, AnswerLine, Recipe, Word
from voicewell.bench.clip_set.scenarios import (
    NOISY_ROOM,
    SCENARIOS,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
    QuickLook,
)
from voicewell.bench.clip_set.source_definitions import SourcePerson, Turn
from voicewell.bench.clip_set.storage import (
    RecordingClock,
    TestClip,
    TestClipSet,
    keep_test_clip_set,
    open_test_clip_set,
)

__all__ = [
    "NOISY_ROOM",
    "SCENARIOS",
    "SHORT_REPLY_SECONDS",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "AnswerLine",
    "QuickLook",
    "Recipe",
    "SourcePerson",
    "RecordingClock",
    "TestClip",
    "TestClipSet",
    "Turn",
    "Word",
    "compose",
    "keep_test_clip_set",
    "open_test_clip_set",
]
