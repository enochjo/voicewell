"""The start of a Bench command on the Mac: a Bench run, a full run or a Quick look, which Test clips it plays, of the
checkout it runs in, and what it keeps; and remaking the Recorded hearings a full run would lack. Every Bench run and
remake of hearings starts here, a test's too."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final

from voicewell.bench.checkout import Checkout
from voicewell.home_shelf import HomeShelf
from voicewell.bench.replaying import (
    Found,
    HearingsRemade,
    Here,
    NotPlayed,
    GpuRenting,
    Recipe,
    Remaking,
    AsHeard,
    Translating,
    checked,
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
    11 to 30 stay in the set, unplayed."""

    clips: ClassVar = Clips.FULL_RUN

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: the first 10 of each."""
        return opened.first(10)


@dataclass(frozen=True)
class QuickLook:
    """A Quick look, `scripts/bench` with no options: the first 3 Test clips of each Scenario, in the set's order, the
    same every time, a reading on an idea in a few minutes."""

    clips: ClassVar = Clips.QUICK_LOOK

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        """The Test clips it plays of `opened`, by Scenario: the first 3 of each."""
        return opened.first(3)


QUICK_LOOK: Final = QuickLook()


@dataclass(frozen=True)
class ToPlay:
    """What a Bench run plays: of the Test clips of `scenarios` in the set `made`, those `chosen`, every Stand-in
    Phone `reading` as heard, or translated (spec #470)."""

    scenarios: Sequence[Recipe]
    made: str
    chosen: FullRun | QuickLook
    reading: AsHeard | Translating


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

    Runs on the machine take turns to play, first come first served, in its `turns` (#117), Quick looks and full runs
    in one line, so only one plays at a time (ADR 144): a turn is taken only to play, once every run that came earlier
    has ended. A run that has to wait first prints at
    once, flushed, whose run it waits for and when that started, then plays by itself; a run that ended however it
    did, killed too, never holds up the next.

    A translated run (spec #470) plays the same Test clips, every Stand-in Phone reading Korean, each translation
    taking as long on its clip's session's clock as it took on the Mac's, so it plays at about real speed; a Test clip
    whose translator gave no answer live has its translation alone left unscored, and one whose Saved lines got none
    all at once its Translation closeness alone, never a broken limit, the run going on. Stopped, with
    nothing played, when its first, small translation fails, as `checked` says, before anything else; a run read as
    heard asks no translator anything.

    Once played, the run is kept in its Report, named by the time on the Mac's clock as it started and `checkout`'s
    branch, as `finished` keeps it, with how long it took on that clock. Stopped, with nothing played, when the set
    can't be opened."""
    shelf, chosen = mac.shelf, to_play.chosen
    ran_at = mac.clock.now()
    if (cant_translate := checked(to_play.reading)) is not None:
        return cant_translate
    checked_out = checkout.checked_out()
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    by_scenario = chosen.of(opened)
    report = ReportToKeep.of(mac.bench_folder / "runs", ran_at, checked_out, opened.fingerprint, chosen.clips)
    played = played_here(
        _every(by_scenario),
        Here(checkout.builds, shelf),
        turn=TurnToPlay(mac.bench_folder / "turns", checked_out.branch, report.when),
        reading=to_play.reading,
    )
    if isinstance(played, NotPlayed):
        return Stopped(played.why)
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    translated = isinstance(to_play.reading, Translating)
    found = Found.of(chosen.clips, names, played.played_with, played.clips, translated)
    return report.finished(found, mac.clock.now(), shelf.size_in_bytes())


@dataclass(frozen=True)
class ToRemake:
    """What remaking Recorded hearings is for: the Test clips a full run plays of `scenarios` in the set `made`, their
    missing hearings remade on a GPU as `renting` rents it."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade | Stopped:
    """Starts remaking, as `scripts/bench remake-hearings` does in `checkout`, on `mac`, the missing Recorded hearings
    of the Test clips a full run plays (`FullRun`) of what `to_remake` names, never any other clip, as `remade_here`
    remakes them: only those with no Recorded hearing that replays as `checkout`'s Listener hears, all on one GPU,
    rented as its `renting` rents it, heard by `checkout`'s code as it is now, and returns once it is rented, never
    waiting on it. Each hearing is kept on the Home shelf as soon as it is made, so running it again carries on with
    what is still missing; nothing is rented when nothing is.

    It replays the clips in the Mac's Bench folder's `turns`, taking turns as a Bench run does. The GPU's log is kept
    on the Home shelf, in a folder of its `remakes`, named by when the remake started and `checkout`'s branch.
    Stopped, with nothing rented, when the set can't be opened; or as `remade_here` stops."""
    shelf, started = mac.shelf, mac.clock.now()
    branch = checkout.checked_out().branch
    opened = open_test_clip_set(to_remake.scenarios, to_remake.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    full_run = FullRun()
    remake_folder = f"{folder_named(Path('remakes'), started, branch)}/"
    return remade_here(
        opened,
        _every(full_run.of(opened)),
        Here(checkout.builds, shelf),
        turn=TurnToPlay(mac.bench_folder / "turns", branch, when_said(started)),
        remaking=Remaking(to_remake.renting, shelf, remake_folder),
        code=checkout.code(),
    )


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    """Every Test clip of `by_scenario`, Scenario by Scenario."""
    return [clip for clips in by_scenario.values() for clip in clips]
