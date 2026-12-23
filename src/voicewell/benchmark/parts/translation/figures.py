"""The Translation benchmark's Metrics, and its figures of a Clip and of a Condition as a run's results keep them: each a
median and a worst, but a Clip's one Normalized erasure. No figure passes or fails."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell.benchmark.parts.metric import Judged, Metric, number_said, seconds_said
from voicewell.benchmark.viewer_file import ViewerClause


def _lower_is_better(name: str, meaning: str, said: Callable[[Any], str]) -> Metric:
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
    """One Clip's figures of the Translation benchmark: its name; each of its Clauses' Latency, in seconds; its
    Normalized erasure, None when no translation showed; and each Clause its reader was shown."""

    name: str
    latencies: tuple[float, ...]
    normalized_erasure: float | None
    clauses: tuple[ViewerClause, ...]

    @property
    def estimates(self) -> list[float]:
        """The Quality estimate of each of its Clauses' forms shown, first and final, as far as estimated."""
        return [
            estimate
            for clause in self.clauses
            for estimate in (clause.first_estimate, clause.final_estimate)
            if estimate is not None
        ]

    def written(self) -> dict[str, Any]:
        """As a run's results keep it."""
        return {
            "name": self.name,
            _LATENCY.name: _median_and_worst(self.latencies, _MILLISECONDS),
            _NORMALIZED_ERASURE.name: self.normalized_erasure,
            _QUALITY_ESTIMATE.name: _median_and_worst(self.estimates, _FOUR_PLACES),
        }


def of_a_condition(clips: Sequence[TranslationFigures]) -> dict[str, Any]:
    """Each Metric over a Condition's `clips`, a Clause weighing the same whichever Clip it is of."""
    erasures = [clip.normalized_erasure for clip in clips if clip.normalized_erasure is not None]
    return {
        _LATENCY.name: _median_and_worst([seconds for clip in clips for seconds in clip.latencies], _MILLISECONDS),
        _NORMALIZED_ERASURE.name: _median_and_worst(erasures, _FOUR_PLACES),
        _QUALITY_ESTIMATE.name: _median_and_worst(
            [estimate for clip in clips for estimate in clip.estimates], _FOUR_PLACES
        ),
    }


# The places figures are kept to: a Latency to the millisecond.
_MILLISECONDS = 3
_FOUR_PLACES = 4


def _median_and_worst(figures: Sequence[float], places: int) -> dict[str, float | None]:
    """The median and the worst, the highest, of `figures`, lower being better; neither when there are none."""
    if not figures:
        return {"median": None, "worst": None}
    return {"median": round(float(np.median(figures)), places), "worst": round(max(figures), places)}
