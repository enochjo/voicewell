from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.benchmark.parts.metric import Figure, Judged, Metric, number_said, seconds_said
from voicewell.benchmark.parts.part import ReadClause


def _lower_is_better(name: str, meaning: str, said: Callable[[Figure], str]) -> Metric:
    judged = Judged({"median": "median", "worst": "worst"}, lambda value, _condition: value)
    return Metric(name, meaning, said, judged)


_LATENCY = _lower_is_better(
    "Latency",
    "Seconds from a Clause's last word until its translation first reached the reader, less Haiku's fixed wait.",
    seconds_said,
)
_NORMALIZED_ERASURE = _lower_is_better(
    "Normalized erasure",
    "Characters taken off the reader's screen, over the characters of the final translations.",
    number_said,
)
_QUALITY_ESTIMATE = _lower_is_better(
    "Quality estimate",
    "How far MetricX judges each Clause, as first and finally shown, strays in meaning, 0 to 25, lower is better.",
    number_said,
)
METRICS = (_LATENCY, _NORMALIZED_ERASURE, _QUALITY_ESTIMATE)


@dataclass(frozen=True)
class TranslationFigures:
    name: str
    latencies: tuple[float, ...]
    normalized_erasure: float | None
    clauses: tuple[ReadClause, ...]

    @property
    def estimates(self) -> list[float]:
        return [
            estimate
            for clause in self.clauses
            for estimate in (clause.first_estimate, clause.final_estimate)
            if estimate is not None
        ]

    def written(self) -> dict[str, object]:
        return {
            "name": self.name,
            _LATENCY.name: _median_and_worst(self.latencies, _MILLISECONDS),
            _NORMALIZED_ERASURE.name: self.normalized_erasure,
            _QUALITY_ESTIMATE.name: _median_and_worst(self.estimates, _FOUR_PLACES),
        }


def of_a_condition(clips: Sequence[TranslationFigures]) -> dict[str, object]:
    erasures = [clip.normalized_erasure for clip in clips if clip.normalized_erasure is not None]
    return {
        _LATENCY.name: _median_and_worst([seconds for clip in clips for seconds in clip.latencies], _MILLISECONDS),
        _NORMALIZED_ERASURE.name: _median_and_worst(erasures, _FOUR_PLACES),
        _QUALITY_ESTIMATE.name: _median_and_worst(
            [estimate for clip in clips for estimate in clip.estimates], _FOUR_PLACES
        ),
    }


_MILLISECONDS = 3
_FOUR_PLACES = 4


def _median_and_worst(figures: Sequence[float], places: int) -> dict[str, Figure]:
    if not figures:
        return {"median": None, "worst": None}
    return {"median": round(float(np.median(figures)), places), "worst": round(max(figures), places)}
