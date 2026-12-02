"""The start of a Bench run or a Quick look on the Mac, as its command starts one: which side is played as main, and
the owner asked to type yes for a remake quoted outside their limits, from what it finds around it, handed in through
the Surroundings port. Every Bench run and Quick look starts here, a test's too."""

import contextlib
from collections.abc import Mapping, Sequence
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, Limits
from voicewell.bench.clearing_hearings import clear_unused_ways_of_hearing
from voicewell.bench.fresh_scores import MAY_NOT_RENT, MayRent, NotRemade, fresh_scores
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.remaking import Remaking
from voicewell.bench.replaying import (
    HearingsShelf,
    Lane,
    Playing,
    Recipe,
    Side,
    TurnToPlay,
    Unchanged,
    open_test_clip_set,
)
from voicewell.bench.report import FullRunReport, QuickLookReport, Report, mains_kept_scores
from voicewell.bench.stopped import Stopped
from voicewell.bench.surroundings import Surroundings
from voicewell.clock import Clock
from voicewell.renting import RunPod


def start_a_bench_run(
    shelf: HomeShelf,
    local_copies: Path,
    bench_folder: Path,
    clock: Clock,
    scenarios: Sequence[Recipe],
    made: str,
    card_kind: str | None,
    runpod: RunPod,
    gpu_secrets: Mapping[str, str],
    limits: Limits,
    surroundings: Surroundings,
) -> Report | Stopped:
    """A full Bench run of `scenarios` in the set `made`, asked for the kind of Card named `card_kind` if any, as the
    Bench command starts one in `surroundings`, on the machine with the Home shelf `shelf`, its copies of Test clip
    sets in `local_copies`, and `clock`, its Report kept in the Mac's Bench folder `bench_folder`'s `runs`, where its
    runs take turns in `turns`. Its own side is the one `surroundings` hands out as this run's. On main that side is
    main, played alone. On a branch, main's latest commit, as `surroundings` hands it out, plays the same Test clips
    beside it, from its own Recorded hearings, its stale ones remade in the same rental by its own code; both sides
    play at once, and the branch plays each clip from a hearing made on the Card main's was, where it has one.

    Every Test clip of `scenarios` in the set, opened as `open_test_clip_set` opens it, is played by each side from a
    Recorded hearing on the Home shelf, on the kind of Card named `card_kind` when it names one, and scored by tcpWER
    against its Answer key (ADR 66), however many people and Temporary voices it has; a clip whose Transcript still
    can't be scored is left unscored, a Bench bug, and the run goes on (ADR 71).

    Before any clip is played, the clips with no Recorded hearing kept are found, and only they are remade, all in one
    rental on GPUs rented from `runpod`, sent `gpu_secrets`, within `limits`, asking the owner to type yes for a quote
    outside them (ADR 45), on GPUs of that kind if one is named, by each side's code; then every clip is played (ADR
    46). A clip whose hearing is kept but refuses to replay is remade the same way once played, and played again; when
    one is first found so after the clips with none were remade, it is left unscored, named with why, for the next run
    to remake. Stopped, naming each clip remade and why, when the remake stops; or when a hearing it brought home still
    won't replay, naming each clip and Phone. A remake that stopped at its quote leaves the clips it didn't reach
    unscored, each named, for the next run to remake. What each GPU the remake rented printed, and its Runpod log, are
    kept in the run's Report's folder, as Remaking's `remake` keeps them.

    Unless the run names a kind of Card, main's side is shown from Main's kept scores (ADR 72) when a side kept by an
    earlier full run, main's or a branch's, in the Report of a run in the machine's `runs`, holds for main's code now,
    the newest such; and when it holds for this run's code too, nothing is played, looked up or rented, and the Report
    says nothing the Bench plays changed. A measure main's code doesn't have yet, as its answer or Main's kept scores
    lack it, is shown as missing on main, and every other measure is compared as usual; nothing more is played or
    rented for it, and a measure main's code has that this code doesn't know is left out (ADR 75).

    Full runs on the machine take turns to play, first come first served, in its `turns` (#117): a turn is taken only
    to play, never while GPUs remake, once every full run that came earlier has ended, and held for every side at once.
    A run whose kept hearing refuses once played gives its turn up while GPUs remake it, and takes another to play it
    again. A run that has to wait first prints at once, flushed, whose run it waits for and when that started, then
    plays by itself; a run that ended however it did, killed too, never holds up the next.

    Once played, the Home shelf is cleared of ways of hearing unused for 30 days, as `clear_unused_ways_of_hearing`
    does, each side's branch needing the ways it played from while the open branches `surroundings` finds are open,
    and the run is kept in its `FullRunReport`, named by the time on `clock` and this run's branch, as `finished` keeps
    it. Stopped, with nothing played, when the set can't be opened on either side."""
    opened = open_test_clip_set(scenarios, made, shelf, local_copies)
    if isinstance(opened, Stopped):
        return opened
    test_clips = opened.test_clips()
    runs = bench_folder / "runs"
    here = surroundings.this_runs_side()
    report = FullRunReport.of(runs, clock.now(), here.name, made)
    turn = TurnToPlay(bench_folder / "turns", Lane.FULL_RUNS, here.name, report.when)
    remaking = Remaking(BenchRentals(runpod, shelf, clock, limits, surroundings.owner_types_yes), gpu_secrets)
    open_branches = surroundings.open_branches()
    mains_latest: contextlib.AbstractContextManager[Side | None] = (
        contextlib.nullcontext() if surroundings.branch == "main" else surroundings.mains_latest()
    )
    with mains_latest as main:
        fresh = fresh_scores(
            Playing(main, here, opened, card_kind, mains_kept_scores(runs), turn),
            test_clips,
            MayRent(remaking, report.folder),
        )
    if isinstance(fresh, Stopped):
        return fresh
    if isinstance(fresh, Unchanged):
        return report.unchanged()
    played_from = {name: side.heard_from for name, side in fresh.sides.items()}
    deleted = clear_unused_ways_of_hearing(HearingsShelf(shelf), played_from, open_branches, report.ran_at)
    return report.finished(
        scenarios, test_clips, fresh, None if main is None else main.name, shelf.size_in_bytes(), deleted
    )


def start_a_quick_look(
    shelf: HomeShelf,
    local_copies: Path,
    bench_folder: Path,
    clock: Clock,
    scenarios: Sequence[Recipe],
    made: str,
    surroundings: Surroundings,
) -> Report | Stopped:
    """A Quick look at `scenarios` in the set `made` (ADR 72), as the Bench command starts one in `surroundings`, on
    the machine `start_a_bench_run` plays on: a hint, in about a minute, of which way a change points. Of the set,
    opened as `open_test_clip_set` opens it, only the first Test clip of each of `scenarios`, in the set's order, is
    played and scored, on this run's side and on main's latest commit, each as `surroundings` hands it out, as
    `start_a_bench_run` plays them, main's shown from Main's kept scores when a side a full run kept holds for main's
    code now; and when that holds for this run's code too, nothing is played. It is kept in its `QuickLookReport`, named
    by the time on `clock` and the branch, as `looked` keeps it. Quick looks take turns among themselves as full runs
    do, and never wait for a full run (#117).

    Refused on main, which has no change to look at. Stopped, saying this change needs a full Bench run, when any clip
    it would play has no Recorded hearing that replays, on either side: it never remakes or rents. Stopped, with
    nothing played, when the set can't be opened."""
    if surroundings.branch == "main":
        return Stopped("A Quick look compares a branch's change with main: run it on a branch.")
    opened = open_test_clip_set(scenarios, made, shelf, local_copies)
    if isinstance(opened, Stopped):
        return opened
    test_clips = opened.test_clips()
    firsts = [next(clip for clip in test_clips if clip.scenario == recipe.scenario) for recipe in scenarios]
    runs = bench_folder / "runs"
    here = surroundings.this_runs_side()
    report = QuickLookReport.of(runs, clock.now(), here.name, made)
    turn = TurnToPlay(bench_folder / "turns", Lane.QUICK_LOOKS, here.name, report.when)
    with surroundings.mains_latest() as main:
        fresh = fresh_scores(
            Playing(main, here, opened, None, mains_kept_scores(runs), turn),
            firsts,
            MAY_NOT_RENT,
        )
        main_name = main.name
    if isinstance(fresh, Stopped):
        return fresh
    if isinstance(fresh, NotRemade):
        return Stopped(f"Quick look: this change needs a full Bench run, as {fresh.why}.")
    return report.looked(firsts, fresh, main_name)
