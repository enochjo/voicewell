"""The Tuning clip set (ADR 140, spec #423): a second stored set of clips, composed as the Test clip set is but from
Source meetings no Test clip's people are in, played only to tune values, never to judge a change. It is made only
when someone deliberately asks, and its Recorded hearings are remade on rented GPUs by a command of its own; no Bench
run of the Test clips and no Quick look ever plays it."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, GpuRenting
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import (
    MAIN,
    Lane,
    MayRent,
    Recipe,
    Remaking,
    Side,
    TestClipSet,
    TurnToPlay,
    Unheard,
    open_test_clip_set,
    side_alone,
)
from voicewell.bench.replaying.test_clip_set import keep_test_clip_set
from voicewell.bench.run_record import Stopped
from voicewell.bench.start_up import Mac
from voicewell.bench.summary import when_said
from voicewell.bench.surroundings import Surroundings
from voicewell.bench.test_clip_set_remaking import SourcePerson, compose

# Why the Tuning clip set's commands are refused on main: a GPU hears by the code of the branch it runs on, as a Bench
# run's does, and main's side is only ever played beside a branch's.
ON_MAIN = Stopped("Play the Tuning clip set on a branch, as a Bench run is run.")


@dataclass(frozen=True)
class TuningClipsHere:
    """The Tuning clip set `opened` on a Mac, to be played by this run's side, `here`, in `turn`, the run started
    `now`."""

    opened: TestClipSet
    here: Side
    turn: TurnToPlay
    now: datetime


def tuning_clips_here(
    mac: Mac, recipes: Sequence[Recipe], made: str, surroundings: Surroundings
) -> TuningClipsHere | Stopped:
    """The Tuning clip set `made` from `recipes`, opened on `mac`, to be played by this run's side as `surroundings`
    hands it out, in the Quick looks' lane, as a few clips are, in a turn of `mac`'s Bench folder. Stopped, with
    nothing played, on main, and when the set can't be opened against `recipes`, saying how to put it right."""
    if surroundings.branch == MAIN:
        return ON_MAIN
    opened = open_test_clip_set(recipes, made, mac.shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return Stopped(
            f"The Tuning clip set {made[:8]} was made from other recipes than the code's TUNING_SCENARIOS, so nothing "
            "was played. Either remake it with scripts/bench remake-tuning-set and record its fingerprint as "
            "TUNING_CLIP_SET, or put the recipes back."
        )
    here = surroundings.this_runs_side()
    now = mac.clock.now()
    return TuningClipsHere(
        opened, here, TurnToPlay(mac.bench_folder / "turns", Lane.QUICK_LOOKS, here.name, when_said(now)), now
    )


def keep_tuning_clip_set(
    recipes: Sequence[Recipe],
    sources: list[SourcePerson],
    test_clip_set: TestClipSet,
    shelf: HomeShelf,
    local_copies: Path,
) -> str | Stopped:
    """Keeps the Tuning clip set of `recipes`, composed from `sources` as the Test clip set is, on `shelf` and a copy in
    `local_copies`, as `keep_test_clip_set` keeps a set, and returns its fingerprint, which the code then records.
    Stopped, with nothing composed or kept, when any of the recipes' Source meetings holds someone who talks in a Test
    clip of `test_clip_set`, naming each such meeting and its people, so the values tuned on it are never tuned on the
    voices they are judged by."""
    in_a_test_clip = test_clip_set.people()
    meetings = {meeting for recipe in recipes for meeting in recipe.source_meetings}
    shared: dict[str, set[str]] = {}
    for person in sources:
        if person.meeting in meetings and person.person in in_a_test_clip:
            shared.setdefault(person.meeting, set()).add(person.person)
    if shared:
        named = "; ".join(f"{meeting}'s people {_and(sorted(shared[meeting]))}" for meeting in sorted(shared))
        return Stopped(
            f"The Tuning clip set wasn't made: {named} are in a Test clip. Its Source meetings must be from AMI sets "
            "none of whose people are in any Test clip."
        )
    return keep_test_clip_set(recipes, partial(compose, sources=sources), shelf, local_copies)


@dataclass(frozen=True)
class TuningClips:
    """The Tuning clip set whose Recorded hearings are remade: the set `made` from `recipes`, those it lacks remade on
    GPUs as `renting` rents them."""

    recipes: Sequence[Recipe]
    made: str
    renting: GpuRenting


def remake_tuning_hearings(mac: Mac, tuning: TuningClips, surroundings: Surroundings) -> str | Stopped:
    """Remakes, on `mac`, the Recorded hearings of the Tuning clip set `tuning` names that this run's side, as
    `surroundings` hands it out, can't replay yet, and says what it did, in plain English. Each Tuning clip is played
    first from the Recorded hearings on the Mac's Home shelf, free, and never scored as the Test clips are, compared
    with main or kept as a result: those with none that replays are remade in one Bench rental within the owner's
    limits (ADR 132), quoted before anything is rented, every GPU ended however it ends, and played again; those with
    one are never remade, so a second run rents nothing. Like any Recorded hearings, they go stale only as ADR 141
    says. It plays in the Quick looks' lane, a few clips as a Quick look's, and keeps what each GPU printed in the
    Mac's Bench folder's `tuning`, in a folder named by the time and the branch.

    Stopped, with nothing rented, on main; when the set can't be opened against the code's recipes; or as a Bench run
    stops a remake, saying why: a quote past a limit names the limit and by how much."""
    tuning_here = tuning_clips_here(mac, tuning.recipes, tuning.made, surroundings)
    if isinstance(tuning_here, Stopped):
        return tuning_here
    here = tuning_here.here
    logs = mac.bench_folder / "tuning" / f"{tuning_here.now:%Y-%m-%d-%H%M%S}-{here.name.replace('/', '-')}"
    clips = tuning_here.opened.test_clips()
    played = side_alone(
        tuning_here.opened,
        clips,
        here,
        turn=tuning_here.turn,
        may_rent=MayRent(Remaking(BenchRentals(tuning.renting, mac.shelf, mac.clock), "Tuning clip"), logs),
    )
    if isinstance(played, Stopped):
        return played
    if played.remake is None:
        return (
            f"Every one of the {len(clips)} Tuning clips already has a Recorded hearing that replays with this code, "
            "so nothing was rented."
        )
    side = played.sides[here.name]
    still = [outcome.why for outcome in side.played.values() if isinstance(outcome, Unheard)]
    remade = played.remake.remade_the_recorded_hearings_of(f"{side.clips_remade} of {len(clips)} Tuning clips")
    return " ".join([remade, *(f"{why}." for why in still), *played.remake.receipt.warnings()])


def _and(names: Sequence[str]) -> str:
    """`names` as a person lists them, as "a, b and c"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
