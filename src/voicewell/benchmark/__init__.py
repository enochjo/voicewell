"""The Benchmark. This interface is its seam: every outside system is handed in rather than built, so a test enters
exactly where each command does."""

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.making_stored_model_outputs import MakingStoredModelOutputs, hear_on_gpus, heard_on_the_gpu
from voicewell.benchmark.two_by_two import (
    TwoByTwo,
    StoredModelOutputsOnShelf,
    kept_clips,
)
from voicewell.benchmark.two_by_two.directions import directions_asked
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.two_by_two_run import run_two_by_two
from voicewell.benchmark.one_side import side
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer import viewer_page

__all__ = [
    "BenchmarkMaterial",
    "Checkouts",
    "MakingStoredModelOutputs",
    "TwoByTwo",
    "Mac",
    "Stopped",
    "StoredModelOutputsOnShelf",
    "run_two_by_two",
    "directions_asked",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_clips",
    "side",
    "viewer_page",
]
