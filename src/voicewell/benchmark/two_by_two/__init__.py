"""The 2×2: either part of the Benchmark, the Diarization benchmark or the Translation benchmark in one direction, whole
Clips in each Condition played from their Stored model outputs through this checkout's code and scored by the part's
Metrics; and how a run compares with the earlier run."""

from voicewell.benchmark.two_by_two.play import SOURCE_LANGUAGE, DiarizationBenchmark, TranslationBenchmark, TwoByTwo
from voicewell.benchmark.two_by_two.stored_outputs import StoredModelOutputsOnShelf
from voicewell.benchmark.two_by_two.kept_clips import PHONE_RATE, Clip, kept_clips

__all__ = [
    "PHONE_RATE",
    "SOURCE_LANGUAGE",
    "DiarizationBenchmark",
    "TranslationBenchmark",
    "TwoByTwo",
    "StoredModelOutputsOnShelf",
    "Clip",
    "kept_clips",
]
