"""A Measure, as both Bench routes score one: figures read from what a side played, shown beside the limit they're
held to."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

type Figures = dict[str, float | None]

# How a Measure with no limit says so beside its figures.
UNLIMITED = "reported, no limit"
# The slowest one in ten.
_SLOWEST_PERCENTILE = 90


@dataclass(frozen=True)
class Measure[Of]:
    """`meaning` says plainly what its figures tell. `figures` reads it from what a side played. `limit` is today's, in
    its own unit, which a plan may change; `said` says a limit as the fact shown beside the figures. One with no limit
    is reported, no limit. Its figures are better lower, as a limit is a most, but for those `higher_better` names."""

    name: str
    meaning: str
    figures: Callable[[Of], Figures]
    limit: float | None = None
    said: Callable[[float], str] = str
    higher_better: tuple[str, ...] = ()

    def shown(self, of: Of, limit: float | None) -> dict[str, Any]:
        """Its figures read from `of`, with beside them the limit: `limit` where the plan gives one, else today's."""
        return {**self.figures(of), "limit": self.limit_said(limit)}

    def held_to(self, figures: Figures, limit: float | None) -> tuple[str | None, dict[str, bool]]:
        """The limit it is held to, `limit` where the plan gives one, else today's, as said, or None for none; and
        whether each of `figures` is past it, never one that is none."""
        held = self.limit if limit is None else limit
        said = None if held is None else self.said(held)
        return said, {name: held is not None and value is not None and value > held for name, value in figures.items()}

    def limit_said(self, limit: float | None) -> str:
        """The limit it is held to, as shown beside its figures: `limit` where the plan gives one, else today's."""
        said, _ = self.held_to({}, limit)
        return UNLIMITED if said is None else said


def number_said(value: float | None) -> str:
    """A figure's value as said beside its name, to two places, or none."""
    return "none" if value is None else f"{round(value, 2):g}"


def typical_and_slowest(seconds: Sequence[float]) -> Figures:
    """The median, and the slowest one in ten, of `seconds`; neither when there are none."""
    if not seconds:
        return {"typical_s": None, "slowest_s": None}
    return {
        "typical_s": round(float(np.median(seconds)), 3),
        "slowest_s": round(float(np.percentile(seconds, _SLOWEST_PERCENTILE)), 3),
    }
