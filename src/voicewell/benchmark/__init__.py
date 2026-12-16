"""The Benchmark. This interface is its seam: every outside system is handed in rather than built, so a test enters
exactly where each command does."""

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.making_stored_model_outputs import MakingStoredModelOutputs, hear_on_gpus, heard_on_the_gpu
from voicewell.benchmark.diarization import (
    Diarization,
    StoredModelOutputsOnShelf,
    kept_clips,
)
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.diarization_run import diarization_benchmark
from voicewell.benchmark.one_side import side
from voicewell.benchmark.translation_run import translation_benchmark
from voicewell.benchmark.viewer import viewer_page
from voicewell.benchmark.translation import (
    Labelling,
    Translation,
    label_meetings,
)

__all__ = [
    "BenchmarkMaterial",
    "Checkouts",
    "MakingStoredModelOutputs",
    "Diarization",
    "Labelling",
    "Mac",
    "StoredModelOutputsOnShelf",
    "Translation",
    "diarization_benchmark",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_clips",
    "label_meetings",
    "side",
    "translation_benchmark",
    "viewer_page",
]
