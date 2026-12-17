"""The Benchmark. This interface is its seam: the command, a run's play, the Translation benchmark, the Mac's folders,
the Viewer, fitting the Voice decisions, and what tests plug in: its material, its Conditions and the making of Stored
model outputs. Every outside system is handed in rather than built, so a test enters exactly where each command does."""

from voicewell.benchmark.clips import BenchmarkMaterial, kept_clips
from voicewell.benchmark.command import Command, FitScorers, Play, command_asked
from voicewell.benchmark.conditions import Conditions
from voicewell.benchmark.fitting import fit_scorers
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.run import PlayedOn, play
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import (
    MakingStoredModelOutputs,
    StoredModelOutputsOnShelf,
    hear_on_gpus,
    heard_on_the_gpu,
)
from voicewell.benchmark.translation import TranslationBenchmark, TranslationDirection
from voicewell.benchmark.viewer.served import viewer_page

__all__ = [
    "BenchmarkMaterial",
    "Command",
    "Conditions",
    "FitScorers",
    "MakingStoredModelOutputs",
    "Mac",
    "Play",
    "PlayedOn",
    "Stopped",
    "StoredModelOutputsOnShelf",
    "TranslationBenchmark",
    "TranslationDirection",
    "command_asked",
    "fit_scorers",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_clips",
    "play",
    "viewer_page",
]
