"""A Measure, as both Bench routes score one: figures read from what a side played, shown beside the limit they're
held to."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

type Figures = dict[str, float | None]

# The slowest one in ten.
_SLOWEST_PERCENTILE = 90


@dataclass(frozen=True)
class Measure[Of]:
    """`figures` reads it from what a side played. `limit` is today's, in its own unit, which a plan may change; `said`
    says a limit as the fact shown beside the figures. One with no limit is reported, no limit."""

    name: str
    figures: Callable[[Of], Figures]
    limit: float | None = None
    said: Callable[[float], str] = str

    def shown(self, of: Of, limit: float | None) -> dict[str, Any]:
        """Its figures read from `of`, with beside them the limit: `limit` where the plan gives one, else today's."""
        return {**self.figures(of), "limit": self.limit_said(limit)}

    def limit_said(self, limit: float | None) -> str:
        """The limit it is held to, as shown beside its figures: `limit` where the plan gives one, else today's."""
        held = self.limit if limit is None else limit
        return "reported, no limit" if held is None else self.said(held)


def typical_and_slowest(seconds: Sequence[float]) -> Figures:
    """The median, and the slowest one in ten, of `seconds`; neither when there are none."""
    if not seconds:
        return {"typical_s": None, "slowest_s": None}
    return {
        "typical_s": round(float(np.median(seconds)), 3),
        "slowest_s": round(float(np.percentile(seconds, _SLOWEST_PERCENTILE)), 3),
    }
