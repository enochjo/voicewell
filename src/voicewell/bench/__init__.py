"""The Bench. This interface is its seam: every outside system is handed in rather than built, so a test enters
exactly where each command does."""

from voicewell.bench.checkouts import Checkouts
from voicewell.bench.filing import filed_by_language
from voicewell.bench.language_material import BenchMaterial
from voicewell.bench.remaking import GpuHearing, hear_on_gpus, heard_on_the_gpu
from voicewell.bench.hearing import (
    Hearing,
    RecordedHearings,
    kept_test_clips,
)
from voicewell.bench.mac import Mac
from voicewell.bench.reading import bench
from voicewell.bench.one_side import side
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching import first_view_said, watching_page
from voicewell.bench.translation import (
    Labelling,
    Translation,
    label_meetings,
)

__all__ = [
    "BenchMaterial",
    "Checkouts",
    "GpuHearing",
    "Hearing",
    "Labelling",
    "Mac",
    "RecordedHearings",
    "Stopped",
    "Translation",
    "bench",
    "filed_by_language",
    "first_view_said",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_test_clips",
    "label_meetings",
    "side",
    "watching_page",
]
