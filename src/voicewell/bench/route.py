"""A Bench route, as a reading and its sides play one, whichever route it is."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar, Protocol

from voicewell.bench.language_material import BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.plan import BenchPlan, Picked, PickedFrom


@dataclass(frozen=True)
class Expected:
    """What playing a side is expected to take: `said` for the plan, None on a route that foretells nothing, and
    `warning`, a line to show before it plays when something about it needs saying, such as its being slow."""

    said: str | None
    warning: str | None


@dataclass(frozen=True)
class PlayedSide:
    """One side as played: its results, and the files kept beside them, each text by its file's name."""

    results: dict[str, Any]
    beside: dict[str, str]


class Route(Protocol):
    """`name` is the route a plan names, and `picked_from` what it picks Moments from. A route that
    `replays_recordings` plays only what was heard before, so a reading first asks each side which picked Moments it
    can't play."""

    name: ClassVar[str]
    picked_from: ClassVar[PickedFrom]
    replays_recordings: ClassVar[bool]

    @property
    def material(self) -> BenchMaterial:
        """The Bench material it plays from."""
        ...

    def picked(self, plan: BenchPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits, else a new one. Raises Stopped when the Stock is short."""
        ...

    def prepared(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """Gets the Mac ready to play `chosen`, and says what playing it is expected to take. Raises Stopped when a
        side couldn't play."""
        ...

    def repeats(self, plan: BenchPlan) -> int:
        """How many times the code before the change plays the plan, each afresh."""
        ...

    def lacked_by(self, material: BenchMaterial, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> bool:
        """Whether code reading `material`, as the code before a change may, lacks any of `chosen` to play."""
        ...

    def unheard(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> list[str]:
        """Each Test clip or meeting of `chosen` this code can't play until it is heard again."""
        ...

    def played(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """`chosen` played as one side of a reading of `plan` by this checkout's code, begun at `started`. Raises
        Stopped when it can't be."""
        ...


def playing_seconds(lengths: Sequence[float], at_a_time: int, seconds_a_played_second: float) -> float:
    """About how long playing `lengths`, in seconds said, `at_a_time`, takes at `seconds_a_played_second`: as long as
    the busiest player, each playing its share or one whole."""
    return seconds_a_played_second * max(sum(lengths) / at_a_time, max(lengths))


def route_of(plan: BenchPlan, routes: Sequence[Route]) -> Route:
    """The route of `routes` that `plan` names, which reading the plan checked there is."""
    [route] = [route for route in routes if route.name == plan.route]
    return route
