"""The start of a Bench run or a Quick look on the Mac, as its command starts one: which side is played as main, and
the owner asked to type yes for a remake quoted outside their limits, from what it finds around it, handed in through
the Surroundings port. Every Bench run and Quick look starts here, a test's too."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, GpuRenting, Stopped
from voicewell.bench.clearing_hearings import clear_unused_ways_of_hearing
from voicewell.bench.replaying import (
    MAY_NOT_RENT,
    HearingsShelf,
    Lane,
    MayRent,
    NotRemade,
    Recipe,
    Remaking,
    TurnToPlay,
    both_sides,
    open_test_clip_set,
)
from voicewell.bench.findings import full_run_found, quick_look_found
from voicewell.bench.report import FullRunReport, QuickLookReport, Report, mains_newest_result
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.surroundings import Surroundings
from voicewell.clock import Clock


@dataclass(frozen=True)
class Mac:
    """The Mac a Bench command runs on: the Home shelf `shelf` it reaches; its Bench folder `bench_folder`, shared by
    every checkout on it, where runs keep their Reports and take turns and Install trials keep their logs; the folder
    `local_copies` of its copies of Test clip sets; and its `clock`."""

    shelf: HomeShelf
    bench_folder: Path
    local_copies: Path
    clock: Clock


@dataclass(frozen=True)
class ToPlay:
    """What a full Bench run plays: the Test clips of `scenarios` in the set `made`, from Recorded hearings made on the
    kind of Card named `card_kind`, RunPod's own name for it, when it names one, on any otherwise; and, on a branch,
    main's latest commit beside it `with_main`, even when main's newest result could be reused."""

    scenarios: Sequence[Recipe]
    made: str
    card_kind: str | None
    with_main: bool


def start_a_bench_run(mac: Mac, renting: GpuRenting, to_play: ToPlay, surroundings: Surroundings) -> Report | Stopped:
    """A full Bench run of what `to_play` names, as the Bench command starts one in `surroundings`, on `mac`, its Report
    kept in the Mac's Bench folder's `runs`, where its runs take turns in `turns`. Its own side is the one
    `surroundings` hands out as this run's. On main that side is main, played alone, and kept as main's newest result
    only when its checkout holds main's latest commit on GitHub, as `surroundings` finds it, the summary's first line
    saying so when it doesn't. On a branch, only the branch is played, and compared with main's newest result: main's
    side as the newest full run in the machine's `runs` that played main's code kept it, on main or beside a branch,
    never a branch's own side; the summary names the commit it was played from and the title of each commit main has
    gained since, as `surroundings` finds them. When there is no usable main's newest result, as none was kept, or the
    newest was played on another Test clip set, or a newer results file is in an older layout or holds other Measures,
    main's latest commit, as `surroundings` hands it out, plays the same Test clips beside the branch, from its own Recorded hearings, its stale
    ones remade in the same rental by its own code, and the summary's first line says why; it is kept as main's newest
    result for later runs. A run `with_main` plays main's latest commit whether or not there is one to reuse, with no
    line saying why, and keeps it as main's newest result the same way. Both sides play at once, and the branch plays
    each clip from a hearing made on the Card main's was, where it has one, main's newest result's too.

    Every Test clip of the Scenarios in the set, opened as `open_test_clip_set` opens it, is played by each side from a
    Recorded hearing on the Mac's Home shelf, on the kind of Card `to_play` names when it names one, and scored by
    tcpWER against its Answer key (ADR 142), however many people and Temporary voices it has; a clip whose Transcript
    still can't be scored is left unscored, a Bench bug, and the run goes on (ADR 142).

    Before any clip is played, the clips with no Recorded hearing kept are found, and only they are remade, all in one
    rental on GPUs as `renting` rents them, asking the owner to type yes for a quote
    outside them (ADR 132), on GPUs of that kind if one is named, by each side's code; then every clip is played (ADR
    141). A clip whose hearing is kept but refuses to replay is remade the same way once played, and played again; when
    one is first found so after the clips with none were remade, it is left unscored, named with why, for the next run
    to remake. Stopped, naming each clip remade and why, when the remake stops; or when a hearing it brought home still
    won't replay, naming each clip and Phone. A remake that stopped at its quote leaves the clips it didn't reach
    unscored, each named, for the next run to remake. What each GPU the remake rented printed, and its Runpod log, are
    kept in the run's Report's folder, as Remaking's `remake` keeps them.

    A run naming a kind of Card plays main's latest commit beside the branch on that kind, and keeps no main's result.
    A measure main's code doesn't have yet, as its answer lacks it, is shown as missing on main, and every other
    measure is compared as usual; nothing more is played or rented for it, and a measure main's code has that this
    code doesn't know is left out (ADR 142).

    Full runs on the machine take turns to play, first come first served, in its `turns` (#117): a turn is taken only
    to play, never while GPUs remake, once every full run that came earlier has ended, and held for every side at once.
    A run whose kept hearing refuses once played gives its turn up while GPUs remake it, and takes another to play it
    again. A run that has to wait first prints at once, flushed, whose run it waits for and when that started, then
    plays by itself; a run that ended however it did, killed too, never holds up the next.

    Once played, the Home shelf is cleared of ways of hearing unused for 30 days, as `clear_unused_ways_of_hearing`
    does, each side's branch needing the ways it played from while the open branches `surroundings` finds are open,
    and the run is kept in its `FullRunReport`, named by the time on the Mac's clock and this run's branch, as
    `finished` keeps it. Stopped, with nothing played, when the set can't be opened on either side."""
    shelf, scenarios, made = mac.shelf, to_play.scenarios, to_play.made
    opened = open_test_clip_set(scenarios, made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    test_clips = opened.test_clips()
    runs = mac.bench_folder / "runs"
    here = surroundings.this_runs_side()
    report = FullRunReport.of(runs, mac.clock.now(), here.name, made)
    turn = TurnToPlay(mac.bench_folder / "turns", Lane.FULL_RUNS, here.name, report.when)
    rentals = BenchRentals(renting.runpod, shelf, mac.clock, renting.limits, surroundings.owner_types_yes)
    remaking = Remaking(rentals, renting.gpu_secrets)
    open_branches = surroundings.open_branches()
    played = both_sides(
        opened,
        test_clips,
        here,
        surroundings,
        lambda: mains_newest_result(runs, opened.fingerprint, quick_looks_too=False),
        play_main=to_play.with_main,
        turn=turn,
        may_rent=MayRent(remaking, report.folder),
        card_kind=to_play.card_kind,
    )
    if isinstance(played, Stopped):
        return played
    played_from = {name: side.heard_from for name, side in played.sides.items()}
    deleted = clear_unused_ways_of_hearing(HearingsShelf(shelf), played_from, open_branches, report.ran_at)
    found = full_run_found(scenarios, test_clips, played, here.name)
    return report.finished(found, shelf.size_in_bytes(), deleted)


def start_a_quick_look(
    mac: Mac, scenarios: Sequence[Recipe], made: str, surroundings: Surroundings, with_main: bool
) -> Report | Stopped:
    """A Quick look at `scenarios` in the set `made` (ADR 142), as the Bench command starts one in `surroundings`, on
    `mac`, as `start_a_bench_run` plays on it: a hint, in about a minute, of which way a change points. Of the set,
    opened as `open_test_clip_set` opens it, only the first Test clip of each of `scenarios`, in the set's order, is
    played and scored on this run's side, as `surroundings` hands it out, and compared with main's newest result for
    those clips, as a full run on a branch compares, its summary naming the commit it was played from and the title of
    each commit main has gained since: main's side as the newest full run or Quick look in the machine's `runs` that
    played main's code kept it, never a branch's own side. When there is no usable one, as for a full run, or
    `with_main`, main's latest commit, as `surroundings` hands it out, plays the same clips beside the branch, as
    `start_a_bench_run` plays them, the summary saying why when it is for want of one; it is kept as main's newest
    result for later Quick looks. It is kept in its `QuickLookReport`, named by the time on the Mac's clock and the
    branch, as `looked` keeps it. Quick looks take turns among themselves as full runs do, and never wait for a full
    run (#117).

    Refused on main, which has no change to look at. Stopped, saying this change needs a full Bench run, when any clip
    it would play has no Recorded hearing that replays, on either side: it never remakes or rents. Stopped, with
    nothing played, when the set can't be opened."""
    if surroundings.branch == "main":
        return Stopped("A Quick look compares a branch's change with main: run it on a branch.")
    opened = open_test_clip_set(scenarios, made, mac.shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    test_clips = opened.test_clips()
    firsts = [next(clip for clip in test_clips if clip.scenario == recipe.scenario) for recipe in scenarios]
    runs = mac.bench_folder / "runs"
    here = surroundings.this_runs_side()
    report = QuickLookReport.of(runs, mac.clock.now(), here.name, made)
    turn = TurnToPlay(mac.bench_folder / "turns", Lane.QUICK_LOOKS, here.name, report.when)
    played = both_sides(
        opened,
        firsts,
        here,
        surroundings,
        lambda: mains_newest_result(runs, opened.fingerprint, quick_looks_too=True),
        play_main=with_main,
        turn=turn,
        may_rent=MAY_NOT_RENT,
        card_kind=None,
    )
    if isinstance(played, Stopped):
        return played
    if isinstance(played, NotRemade):
        return Stopped(f"Quick look: this change needs a full Bench run, as {played.why}.")
    return report.looked(quick_look_found(firsts, played, here.name))
