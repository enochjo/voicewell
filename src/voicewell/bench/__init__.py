"""The Bench (ADR 140). This interface is its seam (ADR 150): every outside system is handed in rather than built, so a
test enters exactly where `voicewell.bench.commands` does."""

from voicewell.bench.checkout import Checkout
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.bench.replay import AS_HEARD, HearingsShelf, KeptHearing, TestClip, Translating, open_test_clip_set
from voicewell.bench.stage2_remake_hearings import GpuRenting, HearingsRemade, hear_on_this_gpu, on_a_rented_gpu
from voicewell.bench.test_clip_set import Recipe
from voicewell.bench.replay.a_test_clip_set import keep_test_clip_set
from voicewell.bench.test_clip_set.definitions import Word
from voicewell.bench.stage4_report.report import Report
from voicewell.bench.run_record import Stopped
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials
from voicewell.bench.test_clip_set.scenarios import (
    NOISY_ROOM,
    PLAYED_SCENARIOS,
    SCENARIOS,
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
)
from voicewell.bench.start_up import (
    Mac,
    ToPlay,
    ToRemake,
    remake_hearings,
    start_a_bench_run,
)
from voicewell.bench.stage1_remake_test_clips import SourcePerson, Turn, compose

__all__ = [
    "AS_HEARD",
    "CANDIDATES",
    "TODAY",
    "Candidate",
    "NOISY_ROOM",
    "PLAYED_SCENARIOS",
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
    "Recipe",
    "Report",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "ToPlay",
    "ToRemake",
    "Translating",
    "Turn",
    "Word",
    "hear_on_this_gpu",
    "compose",
    "keep_test_clip_set",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "remake_hearings",
    "start_a_bench_run",
]
