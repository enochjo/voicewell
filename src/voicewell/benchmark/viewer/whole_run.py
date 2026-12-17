"""The Whole run panel's marks: how each figure of a run moved since the last run, judged by both runs' results as its
part's Metrics judge them, or each figure alone when there is no last run."""

from typing import Any

from voicewell.benchmark.comparison import by_condition
from voicewell.benchmark.part import Metrics
from voicewell.benchmark.viewer.file import WholeRunMark


def whole_run(metrics: Metrics, last_run: dict[str, Any] | None, this_run: dict[str, Any]) -> tuple[WholeRunMark, ...]:
    """How each figure of the results `this_run` moved since the results `last_run`, by Condition, as `metrics`
    judge them; with no last run, None, each has none of its figures."""
    was = None if last_run is None else by_condition(last_run)
    marks: list[WholeRunMark] = []
    for condition in this_run["conditions"]:
        marks += metrics.marks(condition, None if was is None else was.get(condition["condition"], {}))
    return tuple(marks)
