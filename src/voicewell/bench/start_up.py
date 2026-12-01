"""The start of a Bench run or a Quick look on the Mac, as its command starts one: which side is played as main, and
the owner asked to type yes for a remake quoted outside their limits, from what it finds around it, handed in through
the Surroundings port."""

import contextlib
from collections.abc import Iterator, Mapping, Sequence

from voicewell.bench.bench_rental import OWNERS_LIMITS, BenchRentals
from voicewell.bench.remaking import Remaking
from voicewell.bench.replaying import PlayedInCheckout, Recipe
from voicewell.bench.scoreboard import Machine, Scoreboard, compare_with_main, play_the_scenarios, quick_look
from voicewell.bench.stopped import Stopped
from voicewell.bench.surroundings import Surroundings
from voicewell.renting import RunPod


def start_a_bench_run(
    machine: Machine,
    scenarios: Sequence[Recipe],
    made: str,
    card_kind: str | None,
    runpod: RunPod,
    gpu_secrets: Mapping[str, str],
    surroundings: Surroundings,
) -> Scoreboard | Stopped:
    """A full Bench run of `scenarios` in the set `made`, on `machine`, asked for the kind of Card named `card_kind` if
    any, as the Bench command starts one in `surroundings`. Its own side is its checkout's code, played by that
    checkout's `bench-side`. On main that side is main, played alone as `play_the_scenarios` says. On a branch, main
    is played beside it from a clean checkout of main's latest commit, by that checkout's own `bench-side`, as
    `compare_with_main` says. Stale Recorded hearings are remade on GPUs rented from `runpod`, sent `gpu_secrets`,
    within the owner's limits, asking the owner to type yes for a quote outside them (ADR 45)."""
    open_branches = surroundings.open_branches()
    here = _PlayedByItsListener(surroundings)
    rentals = BenchRentals(runpod, machine.shelf, machine.clock, OWNERS_LIMITS, surroundings.owner_types_yes)
    remaking = Remaking(rentals, gpu_secrets)
    if surroundings.branch == "main":
        return play_the_scenarios(machine, scenarios, made, card_kind, here, open_branches, remaking)
    with _mains_latest(surroundings) as mains:
        return compare_with_main(machine, scenarios, made, card_kind, here, mains, open_branches, remaking)


def start_a_quick_look(
    machine: Machine, scenarios: Sequence[Recipe], made: str, surroundings: Surroundings
) -> Scoreboard | Stopped:
    """A Quick look at `scenarios` in the set `made`, on `machine`, as the Bench command starts one in `surroundings`:
    its branch's checkout against a clean checkout of main's latest commit, each played by its own `bench-side`, as
    `quick_look` says. Refused on main, which has no change to look at; it never rents a GPU."""
    if surroundings.branch == "main":
        return Stopped("A Quick look compares a branch's change with main: run it on a branch.")
    with _mains_latest(surroundings) as mains:
        return quick_look(machine, scenarios, made, _PlayedByItsListener(surroundings), mains)


@contextlib.contextmanager
def _mains_latest(surroundings: Surroundings) -> Iterator[PlayedInCheckout]:
    """Main's side, played by its own `bench-side` in a clean checkout of main's latest commit, as `surroundings`
    makes one, and gives up once played."""
    with surroundings.mains_latest_commit() as mains_checkout:
        yield PlayedInCheckout("main", mains_checkout, surroundings.bench_side)


class _PlayedByItsListener(PlayedInCheckout):
    """A run's own side, named for its branch, played as `PlayedInCheckout` plays one, by the code of the checkout it
    runs in, its hearings found by what the Listener that makes them hears with."""

    def __init__(self, surroundings: Surroundings) -> None:
        super().__init__(surroundings.branch, surroundings.checkout, surroundings.bench_side)
        self.builds = surroundings.builds
