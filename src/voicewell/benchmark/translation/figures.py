"""The Translation benchmark's figures of a Clip as it played: Latency and the Quality estimate over its Clauses and
Normalized erasure over the Clip, per Clip and Condition as median and worst. No figure passes or fails."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell.benchmark.comparison import number_said, seconds_said
from voicewell.benchmark.viewer.file import ScoredMetric, ShownFigure, ViewerClause

# Each Metric's name, as results.json keeps its figures and the Viewer shows them.
LATENCY = "Latency"
NORMALIZED_ERASURE = "Normalized erasure"
QUALITY_ESTIMATE = "Quality estimate"
# What each Metric tells, said plainly, as the Viewer shows beside it.
MEANINGS = {
    LATENCY: "Seconds from a Clause's last word until its translation first reached the reader, less Haiku's fixed wait.",
    NORMALIZED_ERASURE: "Characters taken off the reader's screen, over the characters of the final translations.",
    QUALITY_ESTIMATE: "How far MetricX judges each Clause, as first and finally shown, strays in meaning, 0 to 25, lower is better.",
}
# How each Metric's figures are said, with their unit.
SAID: dict[str, Callable[[float | None], str]] = {
    LATENCY: seconds_said,
    NORMALIZED_ERASURE: number_said,
    QUALITY_ESTIMATE: number_said,
}
# The places each Metric's figures are kept to: a Latency to the millisecond.
_PLACES = {LATENCY: 3, NORMALIZED_ERASURE: 4, QUALITY_ESTIMATE: 4}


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
            LATENCY: median_and_worst(LATENCY, self.latencies),
            NORMALIZED_ERASURE: self.normalized_erasure,
            QUALITY_ESTIMATE: median_and_worst(QUALITY_ESTIMATE, self.estimates),
        }

    def shown(self) -> tuple[ScoredMetric, ...]:
        """As the Viewer shows it: Latency and the Quality estimate as median and worst over its Clauses."""
        written = self.written()
        latency, estimate = (
            ScoredMetric(
                metric,
                MEANINGS[metric],
                tuple(ShownFigure(said, SAID[metric](written[metric][said])) for said in ("median", "worst")),
            )
            for metric in (LATENCY, QUALITY_ESTIMATE)
        )
        normalized_erasure = ScoredMetric(
            NORMALIZED_ERASURE,
            MEANINGS[NORMALIZED_ERASURE],
            (ShownFigure("share", number_said(self.normalized_erasure)),),
        )
        return (latency, normalized_erasure, estimate)


def median_and_worst(metric: str, figures: Sequence[float]) -> dict[str, float | None]:
    """The median and the worst, the highest, of `metric`'s `figures`, lower being better; neither when there are none."""
    if not figures:
        return {"median": None, "worst": None}
    places = _PLACES[metric]
    return {"median": round(float(np.median(figures)), places), "worst": round(max(figures), places)}
