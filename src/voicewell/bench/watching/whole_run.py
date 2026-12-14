"""The Whole run panel's marks: how each figure of a run moved from before to after, judged by its sides' results and
its comparison."""

from typing import Any, Literal

from voicewell.bench.hearing.measures import OFFERED
from voicewell.bench.hearing.watching import figure_said
from voicewell.bench.measure import UNLIMITED, number_said
from voicewell.bench.translation.results import FIGURES_SAID, is_translation
from voicewell.bench.watching_file import WholeRunMark

type _Moved = Literal["better", "worse", "about the same"]


def whole_run(before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any]) -> tuple[WholeRunMark, ...]:
    """How each figure of a run moved, by its sides' results and comparison: on Translation, better or worse only
    beyond noise; on Hearing, better being the way its Measure's limit points, about the same when unchanged."""
    if is_translation(after):
        return tuple(
            _translation_mark(name, unit, comparison["figures"].get(figure, {})) for figure, name, unit in FIGURES_SAID
        )
    rows = {row["row"]: row for row in before["rows"]}
    return tuple(
        _hearing_mark(row["row"], measure, figure, rows[row["row"]][measure], figures)
        for row in after["rows"]
        for measure, figures in row.items()
        if isinstance(figures, dict)
        for figure in figures
        if figure != "limit"
    )


def _translation_mark(name: str, unit: str, mark: dict[str, Any]) -> WholeRunMark:
    """A Translation figure as its noise mark judges it; every one is better lower, being a wait, a share taken back
    or a meaning's distance."""
    moved: _Moved = "about the same"
    if "range" in mark and not mark["within_noise"]:
        moved = "better" if mark["change"] < 0 else "worse"
    return WholeRunMark(
        None, name, f"{number_said(mark.get('before'))}{unit}", f"{number_said(mark.get('after'))}{unit}", moved, None
    )


def _hearing_mark(row: str, measure: str, figure: str, before: dict[str, Any], after: dict[str, Any]) -> WholeRunMark:
    """One figure of a Hearing row's Measure, from its figures `before` and `after`."""
    was, now = before.get(figure), after[figure]
    moved: _Moved = "about the same"
    if was is not None and now is not None and was != now:
        moved = "better" if (now < was) != (figure in OFFERED[measure].higher_better) else "worse"
    name, before_said = figure_said(figure, was)
    _, after_said = figure_said(figure, now)
    return WholeRunMark(
        row,
        f"{measure}, {name}",
        before_said,
        after_said,
        moved,
        None if after["limit"] == UNLIMITED else after["limit"],
    )
