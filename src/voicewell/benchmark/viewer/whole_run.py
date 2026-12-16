"""The Whole run panel's marks: how each figure of a run moved from before to after, judged by its sides' results and
its comparison."""

from typing import Any, Literal

from voicewell.benchmark.diarization.metrics import COVERAGE, PURITY, SPEAKER_COUNT_ERROR
from voicewell.benchmark.diarization.viewer import percent_said
from voicewell.benchmark.metric import number_said
from voicewell.benchmark.plan import Languages
from voicewell.benchmark.translation.results import FIGURES_SAID, is_translation
from voicewell.benchmark.viewer_file import WholeRunMark

type _Moved = Literal["better", "worse", "about the same"]


def whole_run(
    pair: Languages, before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any]
) -> tuple[WholeRunMark, ...]:
    """How each figure of a reading of `pair` moved, by its sides' results and comparison: on Translation, beyond noise
    alone; on Diarization, by Condition, the way its Metric points."""
    if is_translation(after):
        return tuple(
            _translation_mark(pair, name, unit, comparison["figures"].get(figure, {}))
            for figure, name, unit in FIGURES_SAID
        )
    was = {condition["condition"]: condition for condition in before["conditions"]}
    return tuple(
        mark
        for condition in after["conditions"]
        for mark in _diarization_marks(pair, condition, was.get(condition["condition"], {}))
    )


def _translation_mark(pair: Languages, name: str, unit: str, mark: dict[str, Any]) -> WholeRunMark:
    """A Translation figure as its noise mark judges it; every one is better lower, being a wait, a share taken back
    or a meaning's distance."""
    moved: _Moved = "about the same"
    if "range" in mark and not mark["within_noise"]:
        moved = "better" if mark["change"] < 0 else "worse"
    return WholeRunMark(
        pair.spoken,
        pair.reading,
        None,
        name,
        f"{number_said(mark.get('before'))}{unit}",
        f"{number_said(mark.get('after'))}{unit}",
        moved,
        None,
    )


def _diarization_marks(pair: Languages, condition: dict[str, Any], before: dict[str, Any]) -> list[WholeRunMark]:
    """Each figure of a Diarization Condition, from its figures `before`, none where before didn't play it, and after:
    a share better higher, Voices better nearer its Speakers."""
    marks = []
    row = condition["condition"]
    for metric in (COVERAGE, PURITY):
        for figure in ("median", "minimum") if metric in condition else ():
            was, now = before.get(metric, {}).get(figure), condition[metric][figure]
            moved: _Moved = "about the same" if was is None or was == now else "better" if now > was else "worse"
            marks.append(
                WholeRunMark(
                    pair.spoken, None, row, f"{metric}, {figure}", percent_said(was), percent_said(now), moved, None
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
                pair.spoken,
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
