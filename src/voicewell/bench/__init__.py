"""The Bench (ADR 140). This interface is its seam (ADR 150): every outside system is handed in rather than built, so a
test enters exactly where each command does."""

from voicewell.bench.checkout import Checkout
from voicewell.bench.clip_set import (
    FITTING_SCENARIOS,
    NOISY_ROOM,
    TALKING_OVER_EACH_OTHER,
    TYPICAL_TABLE,
    EveryClip,
    QuickLook,
    Recipe,
    SourcePerson,
    TestClip,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    open_test_clip_set,
    recipes_of,
)
from voicewell.bench.hearings import AS_HEARD, AsHeard, Guessing, HearingsShelf, KeptHearing, Translating
from voicewell.bench.hearings.hear import record_hearings
from voicewell.bench.hearings.run import GpuRenting, ToRemake, remake_hearings
from voicewell.bench.mac import Mac
from voicewell.bench.report import Report, WatchedClip, WatchedPhone, newest_run
from voicewell.bench.scoring.played_here import ToPlay
from voicewell.bench.scoring.run import bench_run
from voicewell.bench.scoring.translation_closeness import TranslatingWithReferences
from voicewell.bench.stopped import Stopped

__all__ = [
    "AS_HEARD",
    "AsHeard",
    "FITTING_SCENARIOS",
    "NOISY_ROOM",
    "TALKING_OVER_EACH_OTHER",
    "TYPICAL_TABLE",
    "Checkout",
    "EveryClip",
    "GpuRenting",
    "Guessing",
    "HearingsShelf",
    "KeptHearing",
    "Mac",
    "QuickLook",
    "Recipe",
    "Report",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "ToPlay",
    "ToRemake",
    "Translating",
    "TranslatingWithReferences",
    "Turn",
    "Word",
    "bench_run",
    "compose",
    "keep_test_clip_set",
    "newest_run",
    "WatchedClip",
    "WatchedPhone",
    "record_hearings",
    "open_test_clip_set",
    "remake_hearings",
    "recipes_of",
]
