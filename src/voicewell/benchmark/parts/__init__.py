"""The Benchmark's two parts, the Diarization benchmark and the Translation benchmark: each as a run plays it, and as its
kept results are read."""

from collections.abc import Mapping
from typing import Any

from voicewell.benchmark.parts.diarization import DIARIZATION, DIARIZATION_METRICS, DiarizationBenchmark
from voicewell.benchmark.parts.part import (
    Benchmark,
    BenchmarkPart,
    ClauseErrorKind,
    ClauseRule,
    Figures,
    Identity,
    Metrics,
    ToPlay,
    TranslationDirection,
)
from voicewell.benchmark.parts.translation import TRANSLATION, TranslationBenchmark, translation_metrics

__all__ = [
    "Benchmark",
    "BenchmarkPart",
    "ClauseErrorKind",
    "ClauseRule",
    "DIARIZATION",
    "DiarizationBenchmark",
    "Figures",
    "Identity",
    "Metrics",
    "TRANSLATION",
    "ToPlay",
    "TranslationBenchmark",
    "TranslationDirection",
    "metrics_of",
]


def metrics_of(results: Mapping[str, Any]) -> Metrics:
    """How the run that kept `results` is read."""
    direction = results.get("direction")
    if direction is None:
        return DIARIZATION_METRICS
    translating = TranslationDirection.written_as(direction)
    assert translating is not None, "a Translation run always keeps its direction"
    return translation_metrics(translating)
