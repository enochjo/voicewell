"""Where every Bench run and remake of hearings starts, a test's too."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.checkout import Checkout
from voicewell.home_shelf import HomeShelf
from voicewell.bench.replay import (
    AS_HEARD,
    AsHeard,
    Here,
    TestClip,
    TestClipSet,
    Translating,
    TranslatingWithReferences,
    TurnToPlay,
    check,
    open_test_clip_set,
    with_references,
)
from voicewell.bench.stage2_remake_hearings import GpuRenting, HearingsRemade, Remaking, remade_here
from voicewell.bench.stage3_bench_run import Found, played_here
from voicewell.bench.test_clip_set import Recipe
from voicewell.bench.stage4_report.report import Report, ReportToKeep, folder_named
from voicewell.bench.stage4_report.summary import when_said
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
class ToPlay:
    """`scenarios` are every Scenario of the set `made`; a Quick look of `played`, from `candidate`'s Recorded
    hearings (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    played: Sequence[Recipe]
    reading: AsHeard | Translating
    candidate: Candidate = TODAY


def start_a_bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report:
    """A Bench run in `checkout`, playing only its code, in this process, its Report kept in the Bench folder.

    Never rents a GPU (spec #433). Stops, keeping nothing, when the set can't be opened, when a translated run's first
    small translation fails, when a chosen clip has no Recorded hearing, or at the first clip whose every kept hearing
    refuses to replay, naming `remake_hearings`. Runs on the Mac take turns (ADR 144)."""
    shelf = mac.shelf
    ran_at = mac.clock.now()
    check(to_play.reading)
    checked_out = checkout.checked_out()
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    by_scenario = _quick_look(opened, to_play.played)
    candidate = to_play.candidate
    reading: AsHeard | TranslatingWithReferences = AS_HEARD
    if isinstance(to_play.reading, Translating):
        answer_keys = {clip.name: clip.answer_key for clip in _every(by_scenario)}
        # The true words are translated live at the candidate's Beat, as its system plays (#554).
        with hearing_times(candidate.times_heard):
            reading = with_references(to_play.reading, answer_keys, shelf, opened.folder)
    report = ReportToKeep(
        folder_named(mac.bench_folder / "runs", ran_at, checked_out.branch),
        ran_at,
        checked_out,
        opened.fingerprint,
        candidate,
    )
    played = played_here(
        _every(by_scenario),
        Here(checkout.builds(candidate), shelf, candidate),
        turn=TurnToPlay(mac.bench_folder / "turn.lock", checked_out.branch, report.when),
        reading=reading,
    )
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    translated = isinstance(reading, TranslatingWithReferences)
    found = Found.of(names, played.played_with, played.clips, translated)
    return report.finished(found, mac.clock.now(), shelf.size_in_bytes())


@dataclass(frozen=True)
class ToRemake:
    """`candidates` are remade in CANDIDATES's order, whatever order they are given in (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting
    played: Sequence[Recipe]
    candidates: Sequence[Candidate] = (TODAY,)


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade:
    """Asks RunPod for one GPU to remake the missing Recorded hearings of a Quick look's clips, and returns once RunPod
    accepts, never waiting on it. Running it again carries on with what is still missing; nothing is rented when nothing is.
    Stops, with nothing rented, when the set can't be opened, or as `remade_here` stops."""
    shelf, started = mac.shelf, mac.clock.now()
    branch = checkout.checked_out().branch
    opened = open_test_clip_set(to_remake.scenarios, to_remake.made, shelf, mac.local_copies)
    remake_folder = f"{folder_named(Path('remakes'), started, branch)}/"
    return remade_here(
        opened,
        _every(_quick_look(opened, to_remake.played)),
        # In the spec's order whatever order they were named in, so an hour that runs out skips the last (spec #531).
        [
            Here(checkout.builds(candidate), shelf, candidate)
            for candidate in sorted(to_remake.candidates, key=list(CANDIDATES.values()).index)
        ],
        turn=TurnToPlay(mac.bench_folder / "turn.lock", branch, when_said(started)),
        remaking=Remaking(to_remake.renting, shelf, remake_folder, started),
        code=checkout.code(),
    )


def _quick_look(opened: TestClipSet, played: Sequence[Recipe]) -> dict[str, tuple[TestClip, ...]]:
    # ADR 144.
    scenarios = {recipe.scenario for recipe in played}
    return {scenario: clips for scenario, clips in opened.first(3).items() if scenario in scenarios}


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    return [clip for clips in by_scenario.values() for clip in clips]
