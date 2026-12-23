"""The Benchmark. This interface is its seam: the command, a run's play, the Translation benchmark, the Mac's folders,
and what tests plug in: its material, its Conditions and the making of Stored
model outputs. Every outside system is handed in rather than built, so a test enters exactly where each command does."""

from voicewell.benchmark.clips import BenchmarkMaterial, kept_clips
from voicewell.benchmark.command import Command, Play, command_asked
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.parts import TranslationBenchmark, TranslationDirection
from voicewell.benchmark.run import Conditions, PlayedOn, play
from voicewell.benchmark.stored_outputs import (
    MakingStoredModelOutputs,
    StoredModelOutputsOnShelf,
    hear,
    hear_on_gpus,
    heard_on_the_gpu,
)
from voicewell.session.config import SHIPPED_CONFIG, Config

__all__ = [
    "BenchmarkMaterial",
    "Command",
    "Config",
    "Conditions",
    "MakingStoredModelOutputs",
    "Mac",
    "Play",
    "PlayedOn",
    "SHIPPED_CONFIG",
    "StoredModelOutputsOnShelf",
    "TranslationBenchmark",
    "TranslationDirection",
    "command_asked",
    "hear",
    "hear_on_gpus",
    "heard_on_the_gpu",
    "kept_clips",
    "play",
]
