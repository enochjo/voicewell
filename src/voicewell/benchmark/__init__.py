"""The Benchmark. This interface is its seam: every outside system is handed in rather than built, so a test enters
exactly where each command does."""

from voicewell.benchmark.asked import Command, Play, command_asked
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.making_stored_model_outputs import MakingStoredModelOutputs, hear_on_gpus, heard_on_the_gpu
from voicewell.benchmark.two_by_two import (
    TranslationBenchmark,
    TwoByTwo,
    StoredModelOutputsOnShelf,
    kept_clips,
)
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.two_by_two_run import run_two_by_two
from voicewell.benchmark.run_folder import PlayedOn
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer import viewer_page

__all__ = [
    "BenchmarkMaterial",
    "Command",
    "MakingStoredModelOutputs",
    "TwoByTwo",
    "Mac",
    "Play",
    "PlayedOn",
    "Stopped",
    "TranslationBenchmark",
    "TranslationDirection",
    "StoredModelOutputsOnShelf",
    "run_two_by_two",
    "command_asked",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_clips",
    "viewer_page",
]
