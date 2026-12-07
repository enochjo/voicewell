"""The Bench (ADR 140). This interface is its seam (ADR 150): every outside system is handed in rather than built, so a
test enters exactly where each command does."""

from voicewell.bench.checkout import Checkout
from voicewell.bench.clip_set import (
    NOISY_ROOM,
    SCENARIOS,
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
    QuickLook,
    Recipe,
    SourcePerson,
    TestClip,
    Turn,
    Word,
    compose,
    keep_test_clip_set,
    open_test_clip_set,
)
from voicewell.bench.hearings import AS_HEARD, HearingsShelf, KeptHearing, Translating
from voicewell.bench.hearings.hear import record_hearings
from voicewell.bench.hearings.run import GpuRenting, HearingsRemade, ToRemake, remake_hearings
from voicewell.bench.mac import Mac
from voicewell.bench.report import Report
from voicewell.bench.scoring.played_here import ToPlay
from voicewell.bench.scoring.run import bench_run
from voicewell.bench.scoring.translation_closeness import TranslatingWithReferences
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching.run import PhoneToWatch, ToWatch, Watched, watch
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials

__all__ = [
    "AS_HEARD",
    "CANDIDATES",
    "TODAY",
    "Candidate",
    "NOISY_ROOM",
    "SCENARIOS",
    "SHORT_REPLIES",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TODAYS_BUBBLE_DIALS",
    "TYPICAL_TABLE",
    "BubbleDials",
    "Checkout",
    "GpuRenting",
    "HearingsRemade",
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
    "PhoneToWatch",
    "ToWatch",
    "Translating",
    "TranslatingWithReferences",
    "Turn",
    "Watched",
    "Word",
    "bench_run",
    "compose",
    "keep_test_clip_set",
    "record_hearings",
    "open_test_clip_set",
    "remake_hearings",
    "watch",
]
