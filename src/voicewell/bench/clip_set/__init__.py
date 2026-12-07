"""The Test clip set and the Scenarios: composing, keeping and opening a set."""

from voicewell.bench.clip_set.composing import compose
from voicewell.bench.clip_set.definitions import AnswerLine, Recipe, Word
from voicewell.bench.clip_set.scenarios import (
    NOISY_ROOM,
    PLAYED_SCENARIOS,
    SCENARIOS,
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
    quick_look,
)
from voicewell.bench.clip_set.source_definitions import SourcePerson, Turn
from voicewell.bench.clip_set.storage import TestClip, keep_test_clip_set, open_test_clip_set

__all__ = [
    "NOISY_ROOM",
    "PLAYED_SCENARIOS",
    "SCENARIOS",
    "SHORT_REPLIES",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "AnswerLine",
    "Recipe",
    "SourcePerson",
    "TestClip",
    "Turn",
    "Word",
    "compose",
    "keep_test_clip_set",
    "open_test_clip_set",
    "quick_look",
]
