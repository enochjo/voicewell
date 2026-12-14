"""The Bench. This interface is its seam: every outside system is handed in rather than built, so a test enters
exactly where each command does."""

from voicewell.bench.checkouts import Checkouts
from voicewell.bench.hear import GpuHearing, hear_on_gpus, heard_on_the_gpu
from voicewell.bench.hearing import Hearing, RecordedHearings, kept_test_clips
from voicewell.bench.mac import Mac
from voicewell.bench.reading import bench
from voicewell.bench.one_side import side
from voicewell.bench.stopped import Stopped
from voicewell.bench.translation import (
    AnswerSheetMaking,
    Labelling,
    Translation,
    kept_answer_sheet,
    label_meetings,
    make_answer_sheet,
)

__all__ = [
    "AnswerSheetMaking",
    "Checkouts",
    "GpuHearing",
    "Hearing",
    "Labelling",
    "Mac",
    "RecordedHearings",
    "Stopped",
    "Translation",
    "bench",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_answer_sheet",
    "kept_test_clips",
    "label_meetings",
    "make_answer_sheet",
    "side",
]
