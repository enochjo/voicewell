"""The start of a Bench run on the Mac, as its command starts one, a full run or a Quick look: which Test clips it
plays, which side is played as main, from what it finds around it, handed in through the Surroundings port, and what it
keeps. Every Bench run starts here, a test's too."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final

from voicewell.bench.bench_rental import BenchRentals, GpuRenting
from voicewell.bench.clearing_hearings import clear_unused_ways_of_hearing
from voicewell.bench.findings import found
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.mains_newest_result import mains_newest_result
from voicewell.bench.replaying import (
    MAIN,
    MAY_NOT_RENT,
    HearingsShelf,
    Lane,
    MayNotRent,
    MayRent,
    NotRemade,
    Recipe,
    Remaking,
    Reused,
    TestClip,
    TestClipSet,
    TurnToPlay,
    both_sides,
    open_test_clip_set,
)
from voicewell.bench.report import Report, ReportToKeep
from voicewell.bench.run_record import Clips, NoMainsResult, Stopped
from voicewell.bench.surroundings import Surroundings
from voicewell.clock import Clock

# Why a Bench run on main is refused, a full run or a Quick look, with or without --with-main: there is no change to
# compare.
ON_MAIN = Stopped("A Bench run compares a branch with main: run it on a branch.")


@dataclass(frozen=True)
class Mac:
    """The Mac a Bench command runs on: the Home shelf `shelf` it reaches; its Bench folder `bench_folder`, shared by
    every checkout on it, where runs keep their Reports and take turns; the folder `local_copies` of its copies of Test
    clip sets; and its `clock`."""

    shelf: HomeShelf
    bench_folder: Path
    local_copies: Path
    clock: Clock


@dataclass(frozen=True)
class EveryClip:
    """A full Bench run: every Test clip of the set, played from Recorded hearings made on the kind of Card named
    `card_kind`, RunPod's own name for it, when it names one, on any otherwise; those with none that replays remade on
    GPUs as `renting` rents them. It plays in the full runs' lane."""

    renting: GpuRenting
    card_kind: str | None
    clips: ClassVar = Clips.EVERY_CLIP
    lane: ClassVar = Lane.FULL_RUNS

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: every one."""
        return opened.by_scenario()

    def may_rent(self, shelf: HomeShelf, clock: Clock, logs: Path) -> MayRent:
        """It may rent, remaking on GPUs as `renting` rents them, each recorded on `shelf` and timed on `clock`, what
        each GPU left kept in the folder `logs`."""
        return MayRent(Remaking(BenchRentals(self.renting, shelf, clock), "Test clip"), logs)


@dataclass(frozen=True)
class FirstOfEachScenario:
    """A Quick look (ADR 142): the first Test clip of each Scenario, in the set's order, a hint in about a minute of
    which way a change points, on any kind of Card; it never remakes or rents. It plays in the Quick looks' lane."""

    card_kind: ClassVar[None] = None
    clips: ClassVar = Clips.FIRST_OF_EACH_SCENARIO
    lane: ClassVar = Lane.QUICK_LOOKS

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: the first of each."""
        return opened.firsts()

    def may_rent(self, shelf: HomeShelf, clock: Clock, logs: Path) -> MayNotRent:
        """It may not rent."""
        return MAY_NOT_RENT


FIRST_OF_EACH_SCENARIO: Final = FirstOfEachScenario()


@dataclass(frozen=True)
class ToPlay:
    """What a Bench run plays: of the Test clips of `scenarios` in the set `made`, those `chosen`; and main's latest
    commit beside the branch `with_main`, even when main's newest result could be reused."""

    scenarios: Sequence[Recipe]
    made: str
    chosen: EveryClip | FirstOfEachScenario
    with_main: bool


def start_a_bench_run(mac: Mac, to_play: ToPlay, surroundings: Surroundings) -> Report | Stopped:
    """A Bench run of what `to_play` names, as the Bench command starts one in `surroundings`, on `mac`, its Report
    kept in the Mac's Bench folder's `runs`, where its runs take turns in `turns`. Its own side is the one
    `surroundings` hands out as this run's, a branch's: a run on main, with `with_main` or not, is refused before
    anything is fetched or played, as there is no change to compare. A full run and a Quick look are the same run
    over a different choice of Test clips, as `to_play` chooses them, each a Report of its own, its results file
    recording the choice.

    The Test clips chosen of the Scenarios in the set, opened as `open_test_clip_set` opens it, a Quick look's alone
    fetched when the Mac has no copy, are played on the branch and compared with main's newest result, as
    `mains_newest_result` finds it: a full run's only from earlier full runs, a Quick look's from either; the summary
    names the commit it was played from and the title of each commit main has gained since, as `surroundings` finds
    them. When there is no usable one, main's latest commit, as `surroundings` hands it out, plays the same Test clips
    beside the branch, from its own Recorded hearings, and the summary says why first, a Quick look's after its first
    hint line; it is kept as main's newest result for later runs. A run `with_main` plays main's latest commit whether
    or not there is one to reuse, with no line saying why, and keeps it as main's newest result the same way. Both
    sides play at once, and the branch plays each clip from a hearing made on the Card main's was, where it has one,
    main's newest result's too.

    Each clip is played by each side from a Recorded hearing on the Mac's Home shelf and scored by tcpWER against its
    Answer key (ADR 142), however many people and Temporary voices it has; a clip whose Transcript still can't be
    scored is left unscored, a Bench bug, and the run goes on (ADR 142).

    A full run plays every clip first, then remakes only those that came back with no Recorded hearing that replays,
    all in one rental on GPUs as its `renting` rents them, which stops when its quote passes the owner's limits (ADR
    132), on GPUs of its kind of Card if it names one, by each side's code; then plays them again (ADR 141). Stopped,
    naming each clip remade and why, when the remake stops; or when a hearing it brought home still won't replay,
    naming each clip and Phone. A remake that stopped at its quote leaves the clips it didn't reach unscored, each
    named, for the next run to remake. What each GPU the remake rented printed, and its Runpod log, are kept in the
    run's Report's folder, as Remaking's `remake` keeps them. A full run naming a kind of Card plays main's latest
    commit beside the branch on that kind, and keeps no main's result. A Quick look never remakes or rents: Stopped,
    saying this change needs a full Bench run, when any clip it plays has no Recorded hearing that replays, on either
    side.

    A measure main's code doesn't have yet, as its answer lacks it, is shown as missing on main, and every other
    measure is compared as usual; nothing more is played or rented for it, and a measure main's code has that this
    code doesn't know is left out (ADR 142).

    Runs on the machine take turns to play, first come first served, in its `turns` (#117), full runs and Quick looks
    each in a lane of their own, so a Quick look never waits behind a full run: a turn is taken only to play, never
    while GPUs remake, once every run in its lane that came earlier has ended, and held for every side at once. A run
    that has to wait first prints at once, flushed, whose run it waits for and when that started, then plays by
    itself; a run that ended however it did, killed too, never holds up the next.

    Once played, the Home shelf is cleared of ways of hearing unused for 30 days, as `clear_unused_ways_of_hearing`
    does, each side's branch needing the ways it played from while the open branches `surroundings` finds are open,
    and the run is kept in its Report, named by the time on the Mac's clock and this run's branch, as `finished`
    keeps it. Stopped, with nothing played, when the set can't be opened on either side."""
    if surroundings.branch == MAIN:
        return ON_MAIN
    shelf, chosen = mac.shelf, to_play.chosen
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    here = surroundings.this_runs_side()
    clips, card_kind, by_scenario = chosen.clips, chosen.card_kind, chosen.of(opened)
    report = ReportToKeep.of(mac.bench_folder / "runs", mac.clock.now(), here.name, opened.fingerprint, clips)
    turn = TurnToPlay(mac.bench_folder / "turns", chosen.lane, here.name, report.when)
    # A run naming a kind of Card plays main on that kind, so never reuses main's newest result.
    newest = (
        None
        if to_play.with_main or card_kind is not None
        else mains_newest_result(report.earlier(), opened.fingerprint, clips, surroundings)
    )
    open_branches = surroundings.open_branches()
    played = both_sides(
        opened,
        [clip for clips_of_one in by_scenario.values() for clip in clips_of_one],
        here,
        newest if isinstance(newest, Reused) else surroundings,
        turn=turn,
        may_rent=chosen.may_rent(shelf, mac.clock, report.folder),
        card_kind=card_kind,
    )
    if isinstance(played, Stopped):
        return played
    if isinstance(played, NotRemade):
        return Stopped(f"Quick look: this change needs a full Bench run, as {played.why}.")
    played_from = {name: side.heard_from for name, side in played.sides.items()}
    deleted = clear_unused_ways_of_hearing(HearingsShelf(shelf), played_from, open_branches, report.ran_at)
    why = newest if isinstance(newest, NoMainsResult) else None
    return report.finished(found(clips, by_scenario, played, here.name, why), shelf.size_in_bytes(), deleted)
