"""The Translation benchmark: the 2×2 played in one Translation direction, read by a reader Phone, scored by Latency,
Normalized erasure and the Quality estimate; its translator's replies and its Clauses' Quality estimates remembered on
the Mac."""

from voicewell.benchmark.translation.benchmark import TranslationBenchmark, TranslationDirection, TranslationMetrics

__all__ = ["TranslationBenchmark", "TranslationDirection", "TranslationMetrics"]
