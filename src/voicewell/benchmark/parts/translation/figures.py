from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.benchmark.parts.metric import Metric, Scores, seconds_said
from voicewell.benchmark.parts.part import ReadClause, UnestimatedClause
from voicewell.benchmark.said import number_said

_LATENCY = Metric(
    "Latency",
    "Seconds from a Clause's last word until its translation first reached the reader, less Haiku's fixed wait.",
    seconds_said,
    of_a_clip="seconds",
)
_NORMALIZED_ERASURE = Metric(
    "Normalized erasure",
    "Characters taken off the reader's screen, over the characters of the final translations.",
    number_said,
    of_a_clip="share",
)
_QUALITY_ESTIMATE = Metric(
    "Quality estimate",
    "How far MetricX judges each Clause, as first and finally shown, strays in meaning, 0 to 25, lower is better.",
    number_said,
    of_a_clip="estimate",
)
METRICS = (_LATENCY, _NORMALIZED_ERASURE, _QUALITY_ESTIMATE)


@dataclass(frozen=True)
class UnestimatedFigures:
    name: str
    latencies: tuple[float, ...]
    normalized_erasure: float | None
    clauses: tuple[UnestimatedClause, ...]


@dataclass(frozen=True)
class TranslationFigures(UnestimatedFigures):
    clauses: tuple[ReadClause, ...]

    @property
    def estimates(self) -> list[float]:
        return [estimate for clause in self.clauses for estimate in (clause.first_estimate, clause.final_estimate)]

    @property
    def scores(self) -> Scores:
        return {
            **_median_and_worst(_LATENCY, self.latencies, _MILLISECONDS),
            (_NORMALIZED_ERASURE.name, None): self.normalized_erasure,
            **_median_and_worst(_QUALITY_ESTIMATE, self.estimates, _FOUR_PLACES),
        }


def of_a_condition(clips: Sequence[TranslationFigures]) -> Scores:
    erasures = [clip.normalized_erasure for clip in clips if clip.normalized_erasure is not None]
    return {
        **_median_and_worst(_LATENCY, [seconds for clip in clips for seconds in clip.latencies], _MILLISECONDS),
        **_median_and_worst(_NORMALIZED_ERASURE, erasures, _FOUR_PLACES),
        **_median_and_worst(
            _QUALITY_ESTIMATE, [estimate for clip in clips for estimate in clip.estimates], _FOUR_PLACES
        ),
    }


_MILLISECONDS = 3
_FOUR_PLACES = 4


def _median_and_worst(metric: Metric, figures: Sequence[float], places: int) -> Scores:
    median = round(float(np.median(figures)), places) if figures else None
    worst = round(max(figures), places) if figures else None
    return {(metric.name, "median"): median, (metric.name, "worst"): worst}
