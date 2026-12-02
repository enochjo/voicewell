"""The Report: the folder a Bench run or Quick look leaves in the Mac's Bench folder's `runs`, and the one owner of
where things sit in it: a results file for agents and a summary for the owner, as the summary's module words what the
run found. A full run's folder is named by when it started and its branch; a Quick look's sits in `runs`' `quick-looks`
folder, so it is never read for Main's kept scores (ADR 72). It alone knows where things sit in a results file it
writes: it lays out what the run found, and places each side's scores in it as one block, as Replaying keeps a side's
scores; and it reads every past full run's back as Main's kept scores.

A results file is read by another version of the code than wrote it (ADR 75): each side's block is read as Replaying
reads it; a file written before the blocks is read as `voicewell.bench.results_before_the_blocks` reads it, the one
module that knows that older layout, which the Report still writes through it beside the blocks so older code finds its
kept scores too; a file that can't be read at all is skipped, as if it held no side."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Self

from voicewell.bench.comparing import MarkedMove, Move, NotOnMain, ScenarioComparison
from voicewell.bench.findings import LookedAtClip, full_run_found, quick_look_found
from voicewell.bench.fresh_scores import Fresh
from voicewell.bench.replaying import (
    ClipResult,
    Edited,
    Kept,
    Labelled,
    Played,
    Recipe,
    Reused,
    TestClip,
    Unchanged,
    Unheard,
    Unlabelled,
    Unreadable,
    Unscored,
    WayOfHearing,
    side_kept,
    read_kept,
)
from voicewell.bench.replaying.mains_kept_scores import KeptSide, MainsKeptScores
from voicewell.bench.results_before_the_blocks import kept_before_the_block, section
from voicewell.bench.summary import full_run_said, quick_look_said, unchanged_said, when_said
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file and summary, in its folder.
RESULTS = "results.json"
SUMMARY = "summary.md"
# The folder in `runs` holding Quick looks' folders, which is never read for Main's kept scores (ADR 72).
QUICK_LOOKS = "quick-looks"
# Where a full run's results file holds each side's block, by the side's name, its own side's first (#347). Results
# files written before it lack it.
SIDES = "sides"


@dataclass(frozen=True)
class Report:
    """A finished Bench run's or Quick look's Report, as kept: its `folder`, holding its results file and summary, and the
    `summary` itself."""

    folder: Path
    summary: str


def mains_kept_scores(runs: Path) -> MainsKeptScores:
    """Every side kept by a full run whose folder is in `runs`, newest first: how each played, read by measure name
    (ADR 75), and its label. Never a Quick look's, and none before a machine's first run. A results file that can't be
    read, as what isn't valid text or lacks what a results file must hold, holds none."""
    # The first run on a machine finds no `runs` yet.
    folders = runs.iterdir() if runs.is_dir() else []
    kept_in: list[tuple[str, list[KeptSide]]] = []
    for folder in folders:
        if folder.name == QUICK_LOOKS or not (folder / RESULTS).is_file():
            continue
        # Whatever older code, or a branch never merged, wrote: a run never stops for it (ADR 75). A ValueError is
        # what isn't valid text or JSON.
        try:
            kept_in.append(_kept_by(json.loads((folder / RESULTS).read_bytes())))
        except (ValueError, Unreadable):
            continue
    return MainsKeptScores(
        [side for _, sides in sorted(kept_in, key=lambda run: run[0], reverse=True) for side in sides]
    )


def _kept_by(results: Any) -> tuple[str, list[KeptSide]]:
    """When the run whose results file holds `results` ran, and every side it kept, its own side's first, as
    `mains_kept_scores` reads them; raises Unreadable when `results` lacks what a results file must hold."""
    match results:
        case {"ran_at": str(ran_at), "sides": dict(blocks)}:
            sides = [read_kept(block) for block in blocks.values()]
            return ran_at, [KeptSide(played, label) for played, label in sides if label is not None]
        case {"ran_at": str(ran_at)}:
            return ran_at, kept_before_the_block(results)
        case _:
            raise Unreadable("no time the run ran at")


@dataclass(frozen=True)
class _ReportToKeep:
    """A Report, kept in `folder`: of the run on `branch` that started at `ran_at`, on the set kept under
    `fingerprint`."""

    folder: Path
    ran_at: datetime
    branch: str
    fingerprint: str

    @property
    def when(self) -> str:
        """When the run started, as a person reads a time."""
        return when_said(self.ran_at)

    def _naming(self) -> dict[str, object]:
        """What names the run in its results file: its branch, when it ran, which Main's kept scores orders runs by,
        and the set it played."""
        return {"branch": self.branch, "ran_at": self.ran_at.isoformat(), "test_clip_set": self.fingerprint}

    def _kept(self, results: Mapping[str, object], summary: str) -> Report:
        """Writes `results` as the results file and `summary` beside it in the Report's folder, made if it isn't yet, and
        answers the finished run."""
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / RESULTS).write_text(json.dumps(results, indent=1))
        (self.folder / SUMMARY).write_text(summary)
        return Report(self.folder, summary)


def _named(ran_at: datetime, branch: str) -> str:
    """The name of a Report's folder, by when its run started and its branch."""
    return f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


@dataclass(frozen=True)
class FullRunReport(_ReportToKeep):
    """A full Bench run's Report, whose results file is read for Main's kept scores. Its folder is where its remake's
    GPUs' logs are kept too."""

    @classmethod
    def of(cls, runs: Path, ran_at: datetime, branch: str, fingerprint: str) -> Self:
        """The Report of the full run on `branch` that started at `ran_at` on the set kept under `fingerprint`, its
        folder in `runs` named by when it started and its branch."""
        return cls(runs / _named(ran_at, branch), ran_at, branch, fingerprint)

    def unchanged(self) -> Report:
        """Keeps the run as one that played nothing, as nothing the Bench plays changed (ADR 72): its results file says
        so and keeps no side, and its summary says so, as `unchanged_said` words it."""
        return self._kept(
            {**self._naming(), "nothing_the_bench_plays_changed": True}, unchanged_said(self.branch, self.when)
        )

    def finished(
        self,
        scenarios: Sequence[Recipe],
        test_clips: Sequence[TestClip],
        fresh: Fresh,
        main: str | None,
        home_shelf_bytes: int,
        deleted: Sequence[WayOfHearing],
    ) -> Report:
        """Keeps the run that played `test_clips` of `scenarios` on its branch's side, and on `main`'s beside it when
        main played, as `fresh` holds them, as `full_run_found` finds them.

        The results file says, for each side, what it played with, and each kind of Card that heard a clip it scored;
        how many of its clips the remake brought home, of how many in the set, and what the remake's rental cost, as
        its receipt gives it, its dollars to the cent (ADR 45), and each GPU whose Runpod log couldn't be kept; each
        Scenario's scores, each clip's largest place gap and the kind of Card that heard it (ADR 68), and for main each
        measure its code doesn't have yet, held as null (ADR 75); its label, null when it isn't kept, and whether its
        scores were "played" or "reused" (ADR 72). Then each Scenario's comparison with main, null when main didn't
        play; each clip not scored and why; how many bytes the Home shelf holds, `home_shelf_bytes`; each way of
        hearing `deleted` from it, as a version of Recorded hearings (ADR 67); and each side's block, as Replaying keeps
        a side's scores, which Main's kept scores are read from. The summary says it as `full_run_said` words it."""
        found = full_run_found(scenarios, test_clips, fresh, self.branch, main)
        in_set = len(test_clips)
        blocks = {side.name: _block(side.name, fresh) for side in reversed(found.sides)}
        results = {
            **self._naming(),
            "place_limit_samples": PLACE_LIMIT_SAMPLES,
            # The branch's side is at the top of its results file, and main's beside it, as results files before the
            # blocks held them, so older code still finds its kept scores (ADR 75).
            **section(
                found.branch, fresh, in_set, _scores(found.branch.kept), blocks[found.branch.name]["label"], mains=False
            ),
            "main": None
            if found.main is None
            else {
                "played": found.main.side.name,
                **section(
                    found.main.side,
                    fresh,
                    in_set,
                    _scores(found.main.side.kept),
                    blocks[found.main.side.name]["label"],
                    mains=True,
                ),
            },
            "not_scored": [
                {
                    "name": clip.name,
                    "scenario": clip.scenario,
                    "side": clip.side,
                    "why": clip.why,
                    "bench_bug": clip.bench_bug,
                }
                for clip in found.not_scored
            ],
            "comparison": None
            if found.main is None
            else {"scenarios": [_comparison_as_results(compared) for compared in found.main.comparison]},
            "home_shelf_bytes": home_shelf_bytes,
            "hearing_versions_deleted": list(deleted),
            SIDES: blocks,
        }
        summary = full_run_said(self.when, fresh.remake, in_set, found, home_shelf_bytes, deleted)
        return self._kept(results, summary)


@dataclass(frozen=True)
class QuickLookReport(_ReportToKeep):
    """A Quick look's Report, whose results file keeps no label, so it is never read for Main's kept scores (ADR 72)."""

    @classmethod
    def of(cls, runs: Path, ran_at: datetime, branch: str, fingerprint: str) -> Self:
        """The Report of the Quick look on `branch` that started at `ran_at` on the set kept under `fingerprint`, its
        folder named by when it started and its branch in `runs`' `quick-looks` folder."""
        return cls(runs / QUICK_LOOKS / _named(ran_at, branch), ran_at, branch, fingerprint)

    def looked(self, firsts: Sequence[TestClip], fresh: Fresh | Unchanged, main: str) -> Report:
        """Keeps the Quick look that played `firsts` on its branch's side and `main`'s, as `fresh` holds them, as
        `quick_look_found` finds them, or that played nothing, Unchanged, as nothing the Bench plays changed. Its
        results file holds what each side played with, whether main's scores were played or reused, each measure
        main's code doesn't have yet (ADR 75), and each clip's measures on both sides, or why it wasn't scored, and
        whether it got better; its summary says it as `quick_look_said` words it."""
        named = {"quick_look": True, **self._naming()}
        if isinstance(fresh, Unchanged):
            return self._kept(
                {**named, "nothing_the_bench_plays_changed": True},
                quick_look_said(self.branch, self.when, fresh, self.folder),
            )
        found = quick_look_found(firsts, fresh, self.branch, main)
        mains_side = fresh.sides[main]
        results = {
            **named,
            "played_with": fresh.sides[self.branch].played_with,
            "main": {
                "played_with": mains_side.played_with,
                "scores": _scores(mains_side.kept),
                "not_measured": [measure.name for measure in found.not_on_main],
            },
            "scenarios": [_looked_at_as_results(clip) for clip in found.clips],
        }
        return self._kept(results, quick_look_said(self.branch, self.when, found, self.folder))


def _block(name: str, fresh: Fresh) -> dict[str, object]:
    """The side named `name`'s block, as Replaying keeps a side's scores: how it played, as `fresh` holds it, with its
    label, none when it isn't kept."""
    side = fresh.sides[name]
    label = None if isinstance(side.kept, Unlabelled | Edited) else side.kept.label
    return side_kept(Played(side.played_with, side.played, side.loaded, side.heard_from), label)


def _scores(kept: Kept) -> str:
    """Whether a side kept as `kept` was played in its run or reused, Main's kept scores (ADR 72), as its results file
    says it."""
    match kept:
        case Reused():
            return "reused"
        case Labelled() | Unlabelled() | Edited():
            return "played"


def _comparison_as_results(compared: ScenarioComparison) -> dict[str, object]:
    """One Scenario's comparison as the results file holds it: each measure's move, main's mean and the branch's and
    the difference, with its 95% range and whether it is real when it is marked (ADR 66), main's and the difference
    null when main's code doesn't have the measure yet (ADR 75), or null when no clip had it on both sides."""
    return {
        "scenario": compared.scenario,
        "test_clips": compared.test_clips,
        **{measure.name: _move_as_results(move) for measure, move in compared.moves.items()},
        "differences_by_test_clip": {
            clip: {measure.name: difference for measure, difference in differences.items()}
            for clip, differences in compared.differences.items()
        },
    }


def _move_as_results(move: Move | NotOnMain | None) -> dict[str, object] | None:
    """One measure's `move` as the results file holds it, as `_comparison_as_results` says."""
    match move:
        case None:
            return None
        case NotOnMain(branch):
            return {"branch": branch, "main": None, "difference": None}
        case MarkedMove(main, branch, difference, (low, high), real):
            return {"main": main, "branch": branch, "difference": difference, "range": [low, high], "real": real}
        case Move(main, branch, difference):
            return {"main": main, "branch": branch, "difference": difference}


def _looked_at_as_results(clip: LookedAtClip) -> dict[str, object]:
    """One Scenario's clip a Quick look played, as its results file holds it: its measures on both sides, or why it
    wasn't scored, and whether it got better."""
    return {
        "scenario": clip.scenario,
        "test_clip": clip.name,
        "main": _outcome_as_results(clip.main),
        "branch": _outcome_as_results(clip.branch),
        "better": clip.better,
    }


def _outcome_as_results(outcome: ClipResult | Unheard | Unscored) -> dict[str, object]:
    """How a Quick look's clip played on one side, as its results file holds it: its measures, or why it wasn't
    scored."""
    if isinstance(outcome, ClipResult):
        return outcome.as_results()
    return {"why_not_scored": outcome.why}
