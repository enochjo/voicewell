"""How both benchmarks say a Metric's figures and find those that moved, and a wait's median and slowest."""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

type Figures = dict[str, float | None]

# The slowest one in ten.
_SLOWEST_PERCENTILE = 90


def number_said(value: float | None) -> str:
    """A figure's value as said beside its name, to two places, or none."""
    return "none" if value is None else f"{round(value, 2):g}"


def counted(number: float, thing: str) -> str:
    """`number` of `thing`, as said: "1 Clip", "3 voices"."""
    return f"{number_said(number)} {thing}{'s' * (number != 1)}"


def moved(earlier_run: Mapping[str, Any], this_run: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Each figure of `this_run` differing from `earlier_run`'s, by its name, a Metric's as `<Metric>.<figure>`, with
    both values; limits are no figures."""
    was = _figures(earlier_run)
    return {
        name: {"earlier_run": was.get(name), "this_run": value}
        for name, value in _figures(this_run).items()
        if was.get(name) != value
    }


def _figures(results: Mapping[str, Any]) -> dict[str, Any]:
    figures: dict[str, Any] = {}
    for name, value in results.items():
        if isinstance(value, dict):
            figures |= {f"{name}.{figure}": each for figure, each in value.items() if figure != "limit"}
        elif isinstance(value, int | float) and not isinstance(value, bool):
            figures[name] = value
    return figures


def median_and_slowest(seconds: Sequence[float]) -> Figures:
    """The median, and the slowest one in ten, of `seconds`; neither when there are none."""
    if not seconds:
        return {"median_s": None, "slowest_s": None}
    return {
        "median_s": round(float(np.median(seconds)), 3),
        "slowest_s": round(float(np.percentile(seconds, _SLOWEST_PERCENTILE)), 3),
    }
