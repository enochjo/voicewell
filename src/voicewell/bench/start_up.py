"""The start of a Bench command on the Mac: a Bench run, a full run or a Quick look, which Test clips it plays, of the
checkout it runs in, and what it keeps; and remaking the Recorded hearings a full run would lack. Every Bench run and
remake of hearings starts here, a test's too."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final

from voicewell.bench.one_gpu import GpuRenting, OneGpu
from voicewell.bench.checkout import Checkout
from voicewell.bench.findings import found
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import (
    HearingsRemade,
    Here,
    Lane,
    NotPlayed,
    Recipe,
    Remaking,
    TestClip,
    TestClipSet,
    TurnToPlay,
    open_test_clip_set,
    played_here,
    remade_here,
)
from voicewell.bench.report import Report, ReportToKeep, folder_named
from voicewell.bench.run_record import Clips, Stopped
from voicewell.bench.summary import when_said
from voicewell.clock import Clock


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
class FullRun:
    """A full run, `scripts/bench --full`: the first 10 Test clips of each Scenario, the Quick look's among them. Clips
    11 to 30 stay in the set, unplayed. It plays in the full runs' lane."""

    clips: ClassVar = Clips.FULL_RUN
    lane: ClassVar = Lane.FULL_RUNS

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: the first 10 of each."""
        return opened.first(10)


@dataclass(frozen=True)
class QuickLook:
    """A Quick look, `scripts/bench` with no options: the first 3 Test clips of each Scenario, in the set's order, the
    same every time, a reading on an idea in a few minutes. It plays in the Quick looks' lane."""

    clips: ClassVar = Clips.QUICK_LOOK
    lane: ClassVar = Lane.QUICK_LOOKS

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: the first 3 of each."""
        return opened.first(3)


QUICK_LOOK: Final = QuickLook()


@dataclass(frozen=True)
class ToPlay:
    """What a Bench run plays: of the Test clips of `scenarios` in the set `made`, those `chosen`."""

    scenarios: Sequence[Recipe]
    made: str
    chosen: FullRun | QuickLook


def start_a_bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report | Stopped:
    """A Bench run of what `to_play` names, as the Bench command starts one in `checkout`, on `mac`, its Report kept in
    the Mac's Bench folder's `runs`, where its runs take turns in `turns`. It plays only the code of `checkout`, on
    whatever branch, main too, in this process, one Test clip at a time, so the Mac stays usable while it runs (spec
    #433). A full run and a Quick look are the same run over a different choice of Test clips, as `to_play` chooses
    them, each a Report of its own, its results file recording the choice.

    The Test clips chosen of the Scenarios in the set, opened as `open_test_clip_set` opens it, a Quick look's alone
    fetched when the Mac has no copy, are each played from a Recorded hearing on the Mac's Home shelf made as
    `checkout`'s Listener would hear it, and scored by tcpWER against its Answer key (ADR 142), however many people and
    Temporary voices it has; a clip whose Transcript still can't be scored is left unscored, a Bench bug, and the run
    goes on (ADR 142).

    A Bench run never rents a GPU (spec #433). Stopped, naming the clips and the command that remakes their hearings,
    `remake_hearings`, with no results kept, when any clip it chose has no Recorded hearing heard as `checkout`'s
    Listener hears, before anything is played; or when every hearing kept of a clip refuses to replay.

    Runs on the machine take turns to play, first come first served, in its `turns` (#117), full runs and Quick looks
    each in a lane of their own, so a Quick look never waits behind a full run: a turn is taken only to play, never
    while GPUs remake, once every run in its lane that came earlier has ended. A run that has to wait first prints at
    once, flushed, whose run it waits for and when that started, then plays by itself; a run that ended however it
    did, killed too, never holds up the next.

    Once played, the run is kept in its Report, named by the time on the Mac's clock as it started and `checkout`'s
    branch, as `finished` keeps it, with how long it took on that clock. Stopped, with nothing played, when the set
    can't be opened."""
    shelf, chosen = mac.shelf, to_play.chosen
    ran_at = mac.clock.now()
    checked_out = checkout.checked_out()
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    by_scenario = chosen.of(opened)
    report = ReportToKeep.of(mac.bench_folder / "runs", ran_at, checked_out, opened.fingerprint, chosen.clips)
    played = played_here(
        _every(by_scenario),
        Here(checkout.builds, shelf),
        turn=TurnToPlay(mac.bench_folder / "turns", chosen.lane, checked_out.branch, report.when),
    )
    if isinstance(played, NotPlayed):
        return Stopped(played.why)
    return report.finished(found(chosen.clips, by_scenario, played), mac.clock.now(), shelf.size_in_bytes())


@dataclass(frozen=True)
class ToRemake:
    """What remaking Recorded hearings is for: the Test clips a full run plays of `scenarios` in the set `made`, their
    missing hearings remade on a GPU as `renting` rents it."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade | Stopped:
    """Remakes, as `scripts/bench remake-hearings` does in `checkout`, on `mac`, the missing Recorded hearings of the
    Test clips a full run plays (`FullRun`) of what `to_remake` names, never any other clip, as `remade_here` remakes
    them: only those with no Recorded hearing that replays as `checkout`'s Listener hears, all on one GPU, rented as
    its `renting` rents it, for an hour at most, on the Mac's clock, as `OneGpu.run` promises, heard by `checkout`'s
    code as it is now. Each hearing is kept on the Home shelf as soon
    as it is made, so running it again carries on with what is still missing; nothing is rented when nothing is.

    It replays the clips in the full runs' lane of the Mac's Bench folder's `turns`, taking turns as a full run does,
    never while its GPU remakes; only one remake on the Mac rents at a time. What the GPU printed, and its Runpod log, are kept in a folder of the Bench folder's
    `remakes`, named by when it started and `checkout`'s branch. Stopped, with nothing rented, when the set can't be
    opened; or as `remade_here` stops."""
    shelf, started = mac.shelf, mac.clock.now()
    branch = checkout.checked_out().branch
    opened = open_test_clip_set(to_remake.scenarios, to_remake.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    full_run = FullRun()
    return remade_here(
        opened,
        _every(full_run.of(opened)),
        Here(checkout.builds, shelf),
        turn=TurnToPlay(mac.bench_folder / "turns", full_run.lane, branch, when_said(started)),
        remaking=Remaking(OneGpu(to_remake.renting, mac.clock, mac.bench_folder / "one-gpu.lock")),
        code=checkout.code(),
        logs=folder_named(mac.bench_folder / "remakes", started, branch),
    )


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    """Every Test clip of `by_scenario`, Scenario by Scenario."""
    return [clip for clips in by_scenario.values() for clip in clips]
