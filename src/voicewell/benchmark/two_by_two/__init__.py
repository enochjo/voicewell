"""The 2×2: the Diarization and Translation benchmarks played together, whole Clips in each Condition from their
Stored model outputs through this checkout's code, translated for a reader, and scored by their six Metrics; and how
its two sides compare."""

from voicewell.benchmark.two_by_two.play import SOURCE_LANGUAGE, TwoByTwo
from voicewell.benchmark.two_by_two.stored_outputs import StoredModelOutputsOnShelf
from voicewell.benchmark.two_by_two.kept_clips import PHONE_RATE, Clip, kept_clips

__all__ = [
    "PHONE_RATE",
    "SOURCE_LANGUAGE",
    "TwoByTwo",
    "StoredModelOutputsOnShelf",
    "Clip",
    "kept_clips",
]
