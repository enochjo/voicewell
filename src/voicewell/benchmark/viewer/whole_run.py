"""The Whole run panel's marks: how each figure of a run moved since the earlier run, judged by both runs' results, or
each figure alone when there is no earlier run."""

from typing import Any, Literal

from voicewell.benchmark.two_by_two.metrics import (
    COVERAGE,
    LATENCY,
    NORMALIZED_ERASURE,
    PURITY,
    QUALITY_ESTIMATE,
    SPEAKER_COUNT_ERROR,
    by_condition,
)
from voicewell.benchmark.two_by_two.viewer import percent_said
from voicewell.benchmark.metric import number_said
from voicewell.benchmark.viewer_file import WholeRunMark

type _Moved = Literal["better", "worse", "about the same"]


# Each translation Metric's figures, by their names in results and as the panel says them, with the unit after each.
_TRANSLATION_FIGURES = (
    (LATENCY, (("median_s", "median"), ("worst_s", "worst")), " s"),
    (NORMALIZED_ERASURE, (("median", "median"), ("worst", "worst")), ""),
    (QUALITY_ESTIMATE, (("median", "median"), ("worst", "worst")), ""),
)


def whole_run(
    source: str, target: str | None, earlier_run: dict[str, Any] | None, this_run: dict[str, Any]
) -> tuple[WholeRunMark, ...]:
    """How each figure of the results `this_run`, said in `source` and translated into `target` unless None, moved since
    the results `earlier_run`, by Condition, Diarization's first; with no earlier run, None, each has no earlier figure."""
    was = None if earlier_run is None else by_condition(earlier_run)
    marks: list[WholeRunMark] = []
    for condition in this_run["conditions"]:
        then = None if was is None else was.get(condition["condition"], {})
        if SPEAKER_COUNT_ERROR in condition:
            marks += _diarization_marks(source, condition, then)
        if target is not None:
            marks += _translation_marks(source, target, condition, then)
    return tuple(marks)


def _translation_marks(
    source: str, target: str, condition: dict[str, Any], then: dict[str, Any] | None
) -> list[WholeRunMark]:
    """Each translation figure of a Condition, from the earlier run's figures `then`, None with no earlier run and none
    where it didn't translate, to this run's: each better lower."""
    marks = []
    for metric, figures, unit in _TRANSLATION_FIGURES:
        for figure, said in figures:
            was = None if then is None else then.get(metric, {}).get(figure)
            now = condition.get(metric, {}).get(figure)
            moved: _Moved = "about the same"
            if was is not None and now is not None and was != now:
                moved = "better" if now < was else "worse"
            marks.append(
                WholeRunMark(
                    source,
                    target,
                    condition["condition"],
                    f"{metric}, {said}",
                    None if then is None else _said(was, unit),
                    _said(now, unit),
                    moved,
                    None,
                )
            )
    return marks


def _said(figure: float | None, unit: str) -> str:
    """A translation figure as the panel says it, with its unit, or none."""
    return "none" if figure is None else f"{number_said(figure)}{unit}"


def _diarization_marks(source: str, condition: dict[str, Any], then: dict[str, Any] | None) -> list[WholeRunMark]:
    """Each Diarization figure of a Condition, from the earlier run's figures `then`, None with no earlier run and none
    where it didn't play it, to this run's: a share better higher, Voices better nearer its Speakers."""
    marks = []
    row = condition["condition"]
    for metric in (COVERAGE, PURITY):
        for figure in ("median", "minimum") if metric in condition else ():
            was = None if then is None else then.get(metric, {}).get(figure)
            now = condition[metric][figure]
            moved: _Moved = "about the same" if was is None or was == now else "better" if now > was else "worse"
            earlier = None if then is None else percent_said(was)
            marks.append(
                WholeRunMark(source, None, row, f"{metric}, {figure}", earlier, percent_said(now), moved, None)
            )
    speakers = condition[SPEAKER_COUNT_ERROR]["speakers"]
    for figure, said in (("voices_median", "median voices"), ("voices_farthest", "farthest voices")):
        was = None if then is None else then.get(SPEAKER_COUNT_ERROR, {}).get(figure)
        now = condition[SPEAKER_COUNT_ERROR][figure]
        moved = "about the same"
        if was is not None and was != now:
            moved = "better" if abs(now - speakers) < abs(was - speakers) else "worse"
        marks.append(
            WholeRunMark(
                source,
                None,
                row,
                f"{SPEAKER_COUNT_ERROR}, {said}",
                None if then is None else number_said(was),
                number_said(now),
                moved,
                None,
            )
        )
    return marks
