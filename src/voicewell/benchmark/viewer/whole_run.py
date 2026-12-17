"""The Whole run panel's marks: how each figure of a run moved from before to after, judged by its sides' results."""

from typing import Any, Literal

from voicewell.benchmark.two_by_two.metrics import (
    COVERAGE,
    LATENCY,
    NORMALIZED_ERASURE,
    PURITY,
    QUALITY_ESTIMATE,
    SPEAKER_COUNT_ERROR,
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
    source: str, target: str | None, before: dict[str, Any], after: dict[str, Any]
) -> tuple[WholeRunMark, ...]:
    """How each figure after kept of a run said in `source`, and translated into `target` unless None, moved, by
    Condition, the way its Metric points, by its sides' results: the Diarization figures, then the translation ones."""
    was = {condition["condition"]: condition for condition in before["conditions"]}
    marks: list[WholeRunMark] = []
    for condition in after["conditions"]:
        then = was.get(condition["condition"], {})
        if SPEAKER_COUNT_ERROR in condition:
            marks += _diarization_marks(source, condition, then)
        if target is not None:
            marks += _translation_marks(source, target, condition, then)
    return tuple(marks)


def _translation_marks(
    source: str, target: str, condition: dict[str, Any], before: dict[str, Any]
) -> list[WholeRunMark]:
    """Each translation figure of a Condition, from its figures `before`, none where before didn't translate, and
    after: each better lower."""
    marks = []
    for metric, figures, unit in _TRANSLATION_FIGURES:
        for figure, said in figures:
            was, now = before.get(metric, {}).get(figure), condition.get(metric, {}).get(figure)
            moved: _Moved = "about the same"
            if was is not None and now is not None and was != now:
                moved = "better" if now < was else "worse"
            marks.append(
                WholeRunMark(
                    source,
                    target,
                    condition["condition"],
                    f"{metric}, {said}",
                    _said(was, unit),
                    _said(now, unit),
                    moved,
                    None,
                )
            )
    return marks


def _said(figure: float | None, unit: str) -> str:
    """A translation figure as the panel says it, with its unit, or none."""
    return "none" if figure is None else f"{number_said(figure)}{unit}"


def _diarization_marks(source: str, condition: dict[str, Any], before: dict[str, Any]) -> list[WholeRunMark]:
    """Each Diarization figure of a Condition, from its figures `before`, none where before didn't play it, and after:
    a share better higher, Voices better nearer its Speakers."""
    marks = []
    row = condition["condition"]
    for metric in (COVERAGE, PURITY):
        for figure in ("median", "minimum") if metric in condition else ():
            was, now = before.get(metric, {}).get(figure), condition[metric][figure]
            moved: _Moved = "about the same" if was is None or was == now else "better" if now > was else "worse"
            marks.append(
                WholeRunMark(
                    source, None, row, f"{metric}, {figure}", percent_said(was), percent_said(now), moved, None
                )
            )
    speakers = condition[SPEAKER_COUNT_ERROR]["speakers"]
    for figure, said in (("voices_median", "median voices"), ("voices_farthest", "farthest voices")):
        was, now = before.get(SPEAKER_COUNT_ERROR, {}).get(figure), condition[SPEAKER_COUNT_ERROR][figure]
        moved = "about the same"
        if was is not None and was != now:
            moved = "better" if abs(now - speakers) < abs(was - speakers) else "worse"
        marks.append(
            WholeRunMark(
                source,
                None,
                row,
                f"{SPEAKER_COUNT_ERROR}, {said}",
                number_said(was),
                number_said(now),
                moved,
                None,
            )
        )
    return marks
