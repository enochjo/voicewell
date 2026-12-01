"""Main's kept scores (ADR 72): the one owner of a run's results file, the only module that knows its layout. It writes
a finished full run's (`keep`), with each side's scores and label, its remake, its comparison with main and what it
left on the Home shelf; a full run's that played nothing, as nothing the Bench plays changed (`keep_unchanged`); and a
Quick look's (`keep_quick_look`). It reads every past full run's results file back into kept sides, newest first, and
finds the kept side whose label holds for a side now. A side's process never loads it, so editing it never makes main
play again (ADR 72).

A results file is read by another version of the code than wrote it (ADR 75), so it is read by measure name: a measure
a file lacks is not measured, a measure this code doesn't know is left out, and a file that can't be read at all is
skipped, as if it held no side. Only a full run's own folder in a machine's `runs` is read; a Quick look's, kept in
`runs`' `quick-looks` folder, never is, so a Quick look is never shown as Main's kept scores."""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import ClipResult, ScenarioResult, Unreadable, not_measured
from voicewell.bench.replaying.recorded_hearings import Unheard
from voicewell.bench.replaying.sides import (
    Edited,
    Kept,
    Label,
    Labelled,
    Played,
    Reused,
    Unchanged,
    Unlabelled,
    Unscored,
)
from voicewell.hearing import PLACE_LIMIT_SAMPLES

if TYPE_CHECKING:
    from voicewell.bench.comparing import ScenarioComparison

# A run's results file, in its folder.
RESULTS = "results.json"
# The folder in a machine's `runs` holding Quick looks' folders, which is never read for Main's kept scores (ADR 72).
QUICK_LOOKS = "quick-looks"


def run_folder(runs: Path, ran_at: datetime, branch: str) -> Path:
    """The folder in `runs` of the full run on `branch` that started at `ran_at`, named by both, whose results file is
    read for Main's kept scores."""
    return runs / _named(ran_at, branch)


def quick_look_folder(runs: Path, ran_at: datetime, branch: str) -> Path:
    """The folder in `runs` of the Quick look on `branch` that started at `ran_at`, named by both, whose results file
    is never read for Main's kept scores."""
    return runs / QUICK_LOOKS / _named(ran_at, branch)


def _named(ran_at: datetime, branch: str) -> str:
    """A run's folder's name, by when it started and its branch."""
    return f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


@dataclass(frozen=True)
class KeptSide:
    """A side an earlier run kept: how it played, and its `label`."""

    played: Played
    label: Label


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario a `side` didn't score, and why: for want of a Recorded hearing that replays, or, a
    `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 71)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


class RemakeReceipt(Protocol):
    """What the one Bench rental a run's stale Recorded hearings were remade in cost and how it ended, as its receipt
    says it: how many `gpus` it rented; what they `cost` by price and time, and what RunPod had `billed_so_far`, in
    dollars; its `quote`; whether it `stopped_at_its_quote`; and each GPU whose Runpod log couldn't be kept."""

    @property
    def gpus(self) -> int: ...
    @property
    def cost(self) -> Decimal: ...
    @property
    def billed_so_far(self) -> Decimal: ...
    @property
    def quote(self) -> Decimal: ...
    @property
    def stopped_at_its_quote(self) -> bool: ...
    @property
    def runpod_logs_not_kept(self) -> Sequence[str]: ...


@dataclass(frozen=True)
class FinishedSide:
    """One side of a finished full run: its `name`; what it `played_with`, as its answer says; how it played each Test
    clip, `clips`, by name; how many of them the run's remake brought home for it, `clips_remade`; its `scenarios`'
    scores, of the clips it scored; and how it is `kept`, as Replaying's `scores` says."""

    name: str
    played_with: Mapping[str, object]
    clips: Mapping[str, ClipResult | Unheard | Unscored]
    clips_remade: int
    scenarios: Sequence[ScenarioResult]
    kept: Kept


@dataclass(frozen=True)
class FinishedRun:
    """A finished full run, its results file to write: when it `ran_at`; the set it played, kept under `fingerprint`,
    of `test_clips` Test clips; the receipt of the `remake` its stale hearings were remade in, None when there was
    none; the `branch`'s side, and `main`'s when main played beside it; each clip a side didn't score, `not_scored`,
    the branch's first; each Scenario's `comparison` with main, None when main didn't play; and how many bytes the
    Home shelf holds, `home_shelf_bytes`, once the hearing versions named in `hearing_versions_deleted` were."""

    ran_at: datetime
    fingerprint: str
    test_clips: int
    remake: RemakeReceipt | None
    branch: FinishedSide
    main: FinishedSide | None
    not_scored: Sequence[NotScored]
    comparison: "Sequence[ScenarioComparison] | None"
    home_shelf_bytes: int
    hearing_versions_deleted: Sequence[WayOfHearing]


def keep(folder: Path, run: FinishedRun) -> None:
    """Writes `run`'s results file to its `folder`, made if it isn't yet: each side's scores with its label, null when
    it isn't kept, which `MainsKeptScores.read` reads back."""
    mains = run.main
    folder.mkdir(parents=True, exist_ok=True)
    _write(
        folder,
        {
            "branch": run.branch.name,
            "ran_at": run.ran_at.isoformat(),
            "test_clip_set": run.fingerprint,
            "place_limit_samples": PLACE_LIMIT_SAMPLES,
            **_side_as_results(run.branch, run, mains=False),
            "main": None if mains is None else {"played": mains.name, **_side_as_results(mains, run, mains=True)},
            "comparison": None
            if run.comparison is None
            else {"scenarios": [_comparison_as_results(compared) for compared in run.comparison]},
            "not_scored": [asdict(clip) for clip in run.not_scored],
            "home_shelf_bytes": run.home_shelf_bytes,
            "hearing_versions_deleted": list(run.hearing_versions_deleted),
        },
    )


def keep_unchanged(folder: Path, ran_at: datetime, branch: str, fingerprint: str) -> None:
    """Writes to its new `folder` the results file of the full run on `branch` that started at `ran_at`, on the set
    kept under `fingerprint`, which played nothing, as nothing the Bench plays changed (ADR 72); it keeps no side."""
    folder.mkdir(parents=True)
    _write(folder, {**_naming(ran_at, branch, fingerprint), "nothing_the_bench_plays_changed": True})


@dataclass(frozen=True)
class LookedAtClip:
    """The one Test clip of a Scenario a Quick look played: its `scenario` and `name`, how it played on `main` and on
    the `branch`, and whether it got `better`."""

    scenario: str
    name: str
    main: ClipResult | Unheard | Unscored
    branch: ClipResult | Unheard | Unscored
    better: bool


@dataclass(frozen=True)
class LookedAtBoth:
    """What a Quick look played on both sides: what the branch `played_with` and main `mains_played_with`, how main's
    side is `mains_kept`, and each Scenario's clip, `clips`."""

    played_with: Mapping[str, object]
    mains_played_with: Mapping[str, object]
    mains_kept: Kept
    clips: Sequence[LookedAtClip]


def keep_quick_look(
    folder: Path, ran_at: datetime, branch: str, fingerprint: str, looked: LookedAtBoth | Unchanged
) -> None:
    """Writes to its new `folder` the results file of the Quick look on `branch` that started at `ran_at`, on the set
    kept under `fingerprint`: what it `looked` at on both sides, each measure main's code doesn't have yet among them
    (ADR 75), or that nothing was played, as nothing the Bench plays changed. It keeps no label, so `MainsKeptScores`
    never reads it."""
    folder.mkdir(parents=True)
    named = {"quick_look": True, **_naming(ran_at, branch, fingerprint)}
    if isinstance(looked, Unchanged):
        _write(folder, {**named, "nothing_the_bench_plays_changed": True})
        return
    _write(
        folder,
        {
            **named,
            "played_with": looked.played_with,
            "main": {
                "played_with": looked.mains_played_with,
                "scores": _scores(looked.mains_kept),
                "not_measured": [measure.name for measure in not_measured(clip.main for clip in looked.clips)],
            },
            "scenarios": [
                {
                    "scenario": clip.scenario,
                    "test_clip": clip.name,
                    "main": _outcome_as_results(clip.main),
                    "branch": _outcome_as_results(clip.branch),
                    "better": clip.better,
                }
                for clip in looked.clips
            ],
        },
    )


def _naming(ran_at: datetime, branch: str, fingerprint: str) -> dict[str, object]:
    """What names a run in its results file: its branch, when it ran and the set it played."""
    return {"branch": branch, "ran_at": ran_at.isoformat(), "test_clip_set": fingerprint}


def _write(folder: Path, results: Mapping[str, object]) -> None:
    """Writes `results` as the results file in `folder`."""
    (folder / RESULTS).write_text(json.dumps(results, indent=1))


def _side_as_results(side: FinishedSide, run: FinishedRun, mains: bool) -> dict[str, object]:
    """`side` of `run` as its results file holds it: what it played with, and every kind of Card that heard a clip it
    scored; its share of the run's remake; its Scenarios' scores, as `ScenarioResult.as_results` writes them; for
    main's side, each measure its code doesn't have yet (ADR 75); and its label, null when it isn't kept, and whether
    its scores were played in this run or reused, Main's kept scores (ADR 72)."""
    cards = sorted({outcome.card for outcome in side.clips.values() if isinstance(outcome, ClipResult)})
    return {
        "played_with": {**side.played_with, "cards": cards},
        "remake": _remake_as_results(run.remake, side.clips_remade, run.test_clips),
        "scenarios": [scenario.as_results() for scenario in side.scenarios],
        **(
            {
                "not_measured": [
                    measure.name
                    for measure in not_measured(clip for scenario in side.scenarios for clip in scenario.test_clips)
                ]
            }
            if mains
            else {}
        ),
        "label": None if isinstance(side.kept, Unlabelled | Edited) else asdict(side.kept.label),
        "scores": _scores(side.kept),
    }


def _scores(kept: Kept) -> str:
    """Whether a side kept as `kept` was played in its run or reused, Main's kept scores (ADR 72), as its results file
    says it."""
    match kept:
        case Reused():
            return "reused"
        case Labelled() | Unlabelled() | Edited():
            return "played"


def _remake_as_results(remake: RemakeReceipt | None, remade: int, in_set: int) -> dict[str, object] | None:
    """The run's `remake`, as the results file holds it for one side: how many Test clips it remade for that side,
    `remade`, of the `in_set` Test clips in the set, then the whole rental, its dollars to the cent as text; None when
    there was no remake."""
    if remake is None:
        return None
    return {
        "test_clips_remade": remade,
        "test_clips": in_set,
        "gpus": remake.gpus,
        "cost_dollars": f"{remake.cost:.2f}",
        "runpod_billed_dollars_so_far": f"{remake.billed_so_far:.2f}",
        "quote_dollars": f"{remake.quote:.2f}",
        "stopped_at_its_quote": remake.stopped_at_its_quote,
        "runpod_logs_not_kept": list(remake.runpod_logs_not_kept),
    }


def _comparison_as_results(compared: "ScenarioComparison") -> dict[str, object]:
    """One Scenario's comparison as the results file holds it."""
    return {
        "scenario": compared.scenario,
        "test_clips": compared.test_clips,
        **{measure.name: None if move is None else asdict(move) for measure, move in compared.moves.items()},
        "differences_by_test_clip": {
            clip: {measure.name: difference for measure, difference in differences.items()}
            for clip, differences in compared.differences.items()
        },
    }


def _outcome_as_results(outcome: ClipResult | Unheard | Unscored) -> dict[str, object]:
    """How a Quick look's clip played on one side, as its results file holds it: its measures, or why it wasn't
    scored."""
    if isinstance(outcome, ClipResult):
        return outcome.as_results()
    return {"why_not_scored": outcome.why}


@dataclass(frozen=True)
class MainsKeptScores:
    """Every side kept by a past full run, main's or a branch's, `sides`, newest first."""

    sides: Sequence[KeptSide]

    @classmethod
    def read(cls, runs: Path) -> "MainsKeptScores":
        """Every side kept by a full run whose folder is in `runs`, as `of` reads them; a Quick look's never is."""
        # The first run on a machine finds no `runs` yet.
        folders = runs.iterdir() if runs.is_dir() else []
        return cls.of(
            (folder / RESULTS).read_bytes()
            for folder in folders
            if folder.name != QUICK_LOOKS and (folder / RESULTS).is_file()
        )

    @classmethod
    def of(cls, results_files: Iterable[bytes]) -> "MainsKeptScores":
        """Every side kept by a run whose results file is one of `results_files`, newest first: how each played, read
        by measure name (ADR 75), and its label. A results file that can't be read, as what isn't valid text or lacks
        what a results file must hold, holds none."""
        kept: list[tuple[str, list[KeptSide]]] = []
        for results_file in results_files:
            # Whatever older code, or a branch never merged, wrote: a run never stops for it (ADR 75). A ValueError is
            # what isn't valid text or JSON.
            try:
                kept.append(_kept_by(json.loads(results_file)))
            except (ValueError, Unreadable):
                continue
        return cls([side for _, sides in sorted(kept, key=lambda run: run[0], reverse=True) for side in sides])

    def holding_for(self, code: Mapping[str, bytes], fingerprint: str) -> KeptSide | None:
        """The newest kept side whose label holds for `code` now, played on the set kept under `fingerprint`, or None
        when none does (ADR 72)."""
        return next((side for side in self.sides if side.label.holds_for(code, fingerprint)), None)


def _kept_by(results: Any) -> tuple[str, list[KeptSide]]:
    """When the run whose results file holds `results` ran, and every side it kept, as `MainsKeptScores.of` reads
    them; raises Unreadable when `results` lacks what a results file must hold."""
    match results:
        case {"ran_at": str(ran_at)}:
            pass
        case _:
            raise Unreadable("no time the run ran at")
    kept = []
    # A run's own side is its branch's, at the top of its results file, and main's beside it.
    for name, side in ((results.get("branch"), results), ("main", results.get("main"))):
        match side:
            case None:
                continue
            # Older results files, from before labels, kept no side.
            case dict() if side.get("label") is None:
                continue
            case {
                "label": {"code": dict(code), "lock": str(lock), "test_clip_set": str(test_clip_set)},
                "played_with": dict(played_with),
            }:
                label = Label(code, lock, test_clip_set)
            case _:
                raise Unreadable(f"{name}'s side without its label")
        clips: dict[str, ClipResult | Unheard | Unscored] = dict(_read_scores(side))
        # A kept side has no clip unheard, so every clip it didn't score is a Bench bug's.
        match results:
            case {"not_scored": list(not_scored)}:
                pass
            case _:
                raise Unreadable("no list of the clips not scored")
        for clip in not_scored:
            match clip:
                case {"side": str(side_name), "name": str(clip_name), "why": str(why)}:
                    if side_name == name:
                        clips[clip_name] = Unscored(why)
                case _:
                    raise Unreadable(f"a clip not scored, written as {clip!r}")
        played_with = {key: value for key, value in played_with.items() if key != "cards"}
        kept.append(KeptSide(Played(played_with, clips, frozenset(label.code)), label))
    return ran_at, kept


def _read_scores(side: Mapping[str, Any]) -> dict[str, ClipResult]:
    """Each scored clip's result, by its name, from a side's scores as `keep` wrote them, by any version of this
    code, as `ClipResult.read` reads each; raises Unreadable when they lack their Scenarios or clips, or list what wasn't
    measured as no side writes it."""
    match side:
        # Older results files lack a measure rather than name it, so a null speed in them is one with no word right.
        case {"not_measured": list(names)} if all(isinstance(name, str) for name in names):
            listed = {"not_measured": names}
        case {"not_measured": written_as}:
            raise Unreadable(f"a side's scores listing what wasn't measured as {written_as!r}")
        case _:
            listed = {}
    match side:
        case {"scenarios": list(scenarios)}:
            pass
        case _:
            raise Unreadable("a side's scores without their Scenarios")
    read = {}
    for scenario in scenarios:
        match scenario:
            case {"test_clips": list(clips)}:
                pass
            case _:
                raise Unreadable("a Scenario's scores without their clips")
        for clip in clips:
            match clip:
                case {"name": str(clip_name)}:
                    read[clip_name] = ClipResult.read(clip | listed)
                case _:
                    raise Unreadable(f"a Test clip's result written as {clip!r}")
    return read
