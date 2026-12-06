"""Where every Bench run and remake of hearings starts, a test's too."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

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
    AS_HEARD,
    AsHeard,
    Translating,
    TranslatingWithReferences,
    checked,
    with_references,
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
from voicewell.hearing.timeline import hearing_times
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate


@dataclass(frozen=True)
class Mac:
    """`bench_folder` is shared by every checkout on the Mac: runs keep their Reports and take turns there."""

    shelf: HomeShelf
    bench_folder: Path
    local_copies: Path
    clock: Clock


@dataclass(frozen=True)
class QuickLook:
    """The only Bench run: the first 3 Test clips of each of `scenarios`, the same every time (ADR 144)."""

    scenarios: Sequence[Recipe]
    clips: ClassVar = Clips.QUICK_LOOK

    def of(self, opened: TestClipSet) -> dict[str, tuple[TestClip, ...]]:
        played = {recipe.scenario for recipe in self.scenarios}
        return {scenario: clips for scenario, clips in opened.first(3).items() if scenario in played}


@dataclass(frozen=True)
class ToPlay:
    """`scenarios` are every Scenario of the set `made`; `candidate`'s Recorded hearings are played (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    chosen: QuickLook
    reading: AsHeard | Translating
    candidate: Candidate = TODAY


def start_a_bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report | Stopped:
    """A Bench run in `checkout`, playing only its code, in this process, its Report kept in the Bench folder.

    Never rents a GPU (spec #433). Stopped, with nothing played or kept, when the set can't be opened, when a translated
    run's first small translation fails, or when a chosen clip has no Recorded hearing, naming `remake_hearings`; and,
    with no results kept, when every hearing kept of a clip refuses to replay. Runs on the Mac take turns (ADR 144)."""
    shelf, chosen = mac.shelf, to_play.chosen
    ran_at = mac.clock.now()
    if (cant_translate := checked(to_play.reading)) is not None:
        return cant_translate
    checked_out = checkout.checked_out()
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    by_scenario = chosen.of(opened)
    candidate = to_play.candidate
    reading: AsHeard | TranslatingWithReferences = AS_HEARD
    if isinstance(to_play.reading, Translating):
        answer_keys = {clip.name: clip.answer_key for clip in _every(by_scenario)}
        # The true words are translated live at the candidate's Beat, as its system plays (#554).
        with hearing_times(candidate.times_heard):
            reading = with_references(to_play.reading, answer_keys, shelf, opened.folder)
    report = ReportToKeep.of(
        mac.bench_folder / "runs", ran_at, checked_out, opened.fingerprint, chosen.clips, candidate
    )
    played = played_here(
        _every(by_scenario),
        Here(checkout.builds(candidate), shelf, candidate),
        turn=TurnToPlay(mac.bench_folder / "turns", checked_out.branch, report.when),
        reading=reading,
    )
    if isinstance(played, NotPlayed):
        return Stopped(played.why)
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    translated = isinstance(reading, TranslatingWithReferences)
    found = Found.of(chosen.clips, names, played.played_with, played.clips, translated)
    return report.finished(found, mac.clock.now(), shelf.size_in_bytes())


@dataclass(frozen=True)
class ToRemake:
    """`candidates` are remade in CANDIDATES's order, whatever order they are given in (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting
    chosen: QuickLook
    candidates: Sequence[Candidate] = (TODAY,)


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade | Stopped:
    """Rents one GPU to remake the missing Recorded hearings of a Quick look's clips, and returns once it is rented,
    never waiting on it. Running it again carries on with what is still missing; nothing is rented when nothing is.
    Stopped, with nothing rented, when the set can't be opened, or as `remade_here` stops."""
    shelf, started = mac.shelf, mac.clock.now()
    branch = checkout.checked_out().branch
    opened = open_test_clip_set(to_remake.scenarios, to_remake.made, shelf, mac.local_copies)
    if isinstance(opened, Stopped):
        return opened
    remake_folder = f"{folder_named(Path('remakes'), started, branch)}/"
    return remade_here(
        opened,
        _every(to_remake.chosen.of(opened)),
        # In the spec's order whatever order they were named in, so an hour that runs out skips the last (spec #531).
        [
            Here(checkout.builds(candidate), shelf, candidate)
            for candidate in sorted(to_remake.candidates, key=list(CANDIDATES.values()).index)
        ],
        turn=TurnToPlay(mac.bench_folder / "turns", branch, when_said(started)),
        remaking=Remaking(to_remake.renting, shelf, remake_folder),
        code=checkout.code(),
    )


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    return [clip for clips in by_scenario.values() for clip in clips]
