"""What a run asks of the part of the Benchmark it plays: the run as played, and what playing it is expected to take."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Expected:
    """What playing a run is expected to take: `said`, such as how long it should take, None when it foretells
    nothing, and `warning`, a line to show before it plays when something about it needs saying, such as its being
    slow."""

    said: str | None
    warning: str | None


@dataclass(frozen=True)
class PlayedRun:
    """A run as played: its results, and the files kept beside them, each text by its file's name."""

    results: dict[str, Any]
    beside: dict[str, str]


def playing_seconds(lengths: Sequence[float], at_a_time: int, seconds_a_played_second: float) -> float:
    """About how long playing `lengths`, in seconds said, `at_a_time`, takes at `seconds_a_played_second`: as long as
    the busiest player, each playing its share or one whole."""
    return seconds_a_played_second * max(sum(lengths) / at_a_time, max(lengths))
