"""The Whole run panel's marks: how each figure of a run moved from before to after, judged by its sides' results and
its comparison."""

from typing import Any, Literal

from voicewell.bench.hearing.measures import OFFERED
from voicewell.bench.hearing.watching import figure_said
from voicewell.bench.measure import UNLIMITED, number_said
from voicewell.bench.plan import Languages, row_named
from voicewell.bench.translation.results import FIGURES_SAID, is_translation
from voicewell.bench.watching_file import WholeRunMark

type _Moved = Literal["better", "worse", "about the same"]


def whole_run(
    pair: Languages, before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any]
) -> tuple[WholeRunMark, ...]:
    """How each figure of a reading of `pair` moved, by its sides' results and comparison: on Translation, beyond noise
    alone; on Hearing, only one held to a limit, better the way the limit points."""
    if is_translation(after):
        return tuple(
            _translation_mark(pair, name, unit, comparison["figures"].get(figure, {}))
            for figure, name, unit in FIGURES_SAID
        )
    # A first reading's before has no rows.
    rows = {row_named(row): row for row in before.get("rows", [])}
    return tuple(
        _hearing_mark(pair, row_named(row), measure, figure, rows.get(row_named(row), {}).get(measure, {}), figures)
        for row in after["rows"]
        for measure, figures in row.items()
        if isinstance(figures, dict)
        for figure in figures
        if figure != "limit"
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


def _hearing_mark(
    pair: Languages, row: str, measure: str, figure: str, before: dict[str, Any], after: dict[str, Any]
) -> WholeRunMark:
    """One figure of a Hearing row's Measure, from its figures `before` and `after`."""
    was, now = before.get(figure), after[figure]
    limited = after["limit"] != UNLIMITED
    moved: _Moved = "about the same"
    if limited and was is not None and now is not None and was != now:
        moved = "better" if (now < was) != (figure in OFFERED[measure].higher_better) else "worse"
    name, before_said = figure_said(figure, was)
    _, after_said = figure_said(figure, now)
    return WholeRunMark(
        pair.spoken,
        pair.reading,
        row,
        f"{measure}, {name}",
        before_said,
        after_said,
        moved,
        after["limit"] if limited else None,
    )
