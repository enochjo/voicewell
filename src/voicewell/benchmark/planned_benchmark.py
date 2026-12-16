"""What a run and its sides ask of a benchmark: a Translation plan's benchmark picked, readied and played, and either
benchmark's played side and what playing it is expected to take."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar, Protocol

from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.plan import BenchmarkPlan, Picked, PickedFrom


@dataclass(frozen=True)
class Expected:
    """What playing a side is expected to take: `said` for the plan, None on a benchmark that foretells nothing, and
    `warning`, a line to show before it plays when something about it needs saying, such as its being slow."""

    said: str | None
    warning: str | None


@dataclass(frozen=True)
class PlayedSide:
    """One side as played: its results, and the files kept beside them, each text by its file's name."""

    results: dict[str, Any]
    beside: dict[str, str]


class PlannedBenchmark(Protocol):
    """A benchmark a plan names: `name` is the benchmark a plan names, and `picked_from` what it picks utterances
    from."""

    name: ClassVar[str]
    picked_from: ClassVar[PickedFrom]

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material it plays from."""
        ...

    def picked(self, plan: BenchmarkPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits, else a new one. Raises Stopped when the Stock is short."""
        ...

    def prepared(self, plan: BenchmarkPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """Gets the Mac ready to play `chosen`, and says what playing it is expected to take. Raises Stopped when a
        side couldn't play."""
        ...

    def played(self, plan: BenchmarkPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """`chosen` played as one side of a reading of `plan` by this checkout's code, begun at `started`. Raises
        Stopped when it can't be."""
        ...


def playing_seconds(lengths: Sequence[float], at_a_time: int, seconds_a_played_second: float) -> float:
    """About how long playing `lengths`, in seconds said, `at_a_time`, takes at `seconds_a_played_second`: as long as
    the busiest player, each playing its share or one whole."""
    return seconds_a_played_second * max(sum(lengths) / at_a_time, max(lengths))
