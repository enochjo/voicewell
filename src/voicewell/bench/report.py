"""The Report: the folder a Bench run or Quick look leaves in the Mac's Bench folder's `runs`, and the one owner of what
it holds, a results file for agents and a summary for the owner, as the summary's module words it. A full run's folder
is named by when it started and its branch; a Quick look's sits in `runs`' `quick-looks` folder, so it is never read
for Main's kept scores (ADR 72). It alone knows a results file's layout: it writes each, and reads every past full
run's back as Main's kept scores.

A results file is read by another version of the code than wrote it (ADR 75), so it is read by measure name: a measure
a file lacks is not measured, a measure this code doesn't know is left out, and a file that can't be read at all is
skipped, as if it held no side."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Self

from voicewell.bench.bench_rental import Receipt
from voicewell.bench.comparing import ScenarioComparison, compare
from voicewell.bench.fresh_scores import Fresh, FreshSide
from voicewell.bench.replaying import (
    ClipResult,
    Kept,
    Recipe,
    Reused,
    TestClip,
    Unchanged,
    Unheard,
    Unscored,
    WayOfHearing,
)
from voicewell.bench.replaying.mains_kept_scores import KeptSide, MainsKeptScores
from voicewell.bench.replaying.sides import Edited, Label, Labelled, Played, Unlabelled
from voicewell.bench.replaying.measures import ScenarioResult, Unreadable, not_measured
from voicewell.bench.summary import (
    AgainstMain,
    LookedAtClip,
    NotScored,
    ScoredSide,
    full_run_said,
    quick_look_said,
    unchanged_said,
    when_said,
)
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file and summary, in its folder.
RESULTS = "results.json"
SUMMARY = "summary.md"
# The folder in `runs` holding Quick looks' folders, which is never read for Main's kept scores (ADR 72).
QUICK_LOOKS = "quick-looks"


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
    kept: list[tuple[str, list[KeptSide]]] = []
    for folder in folders:
        if folder.name == QUICK_LOOKS or not (folder / RESULTS).is_file():
            continue
        # Whatever older code, or a branch never merged, wrote: a run never stops for it (ADR 75). A ValueError is
        # what isn't valid text or JSON.
        try:
            kept.append(_kept_by(json.loads((folder / RESULTS).read_bytes())))
        except (ValueError, Unreadable):
            continue
    return MainsKeptScores([side for _, sides in sorted(kept, key=lambda run: run[0], reverse=True) for side in sides])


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
        main played, as `fresh` holds them: each Scenario's score is the mean of its scored clips', and no score is
        averaged across Scenarios; each is compared with main's clip by clip, as `compare` compares them, when main
        played. A clip unheard is named not scored, with why, and a clip unscored is named a Bench bug (ADR 71).

        The results file says, for each side, what it played with, and each kind of Card that heard a clip it scored;
        how many of its clips the remake brought home, of how many in the set, and what the remake's rental cost, as
        its receipt gives it, its dollars to the cent (ADR 45), and each GPU whose Runpod log couldn't be kept; each
        Scenario's scores, each clip's largest place gap and the kind of Card that heard it (ADR 68), and for main each
        measure its code doesn't have yet, held as null (ADR 75); its label, null when it isn't kept, and whether its
        scores were "played" or "reused" (ADR 72). Then each Scenario's comparison with main, null when main didn't
        play; each clip not scored and why; how many bytes the Home shelf holds, `home_shelf_bytes`; and each way of
        hearing `deleted` from it, as a version of Recorded hearings (ADR 67). The summary says it as `full_run_said`
        words it."""
        remake = fresh.remake
        branchs, not_scored = _scored(self.branch, fresh.sides[self.branch], scenarios, test_clips)
        against: AgainstMain | None = None
        if main is not None:
            mains, mains_not_scored = _scored(main, fresh.sides[main], scenarios, test_clips)
            not_scored += mains_not_scored
            against = AgainstMain(
                mains,
                [
                    compare(mine.scenario, theirs.test_clips, mine.test_clips)
                    for mine, theirs in zip(branchs.scenarios, mains.scenarios, strict=True)
                ],
            )
        in_set = len(test_clips)
        results = {
            **self._naming(),
            "place_limit_samples": PLACE_LIMIT_SAMPLES,
            # The branch's side is at the top of its results file, and main's beside it (`_kept_by`).
            **_section(branchs, fresh, in_set, mains=False),
            "main": None
            if against is None
            else {"played": against.side.name, **_section(against.side, fresh, in_set, mains=True)},
            "not_scored": [asdict(clip) for clip in not_scored],
            "comparison": None
            if against is None
            else {"scenarios": [_comparison_as_results(compared) for compared in against.comparison]},
            "home_shelf_bytes": home_shelf_bytes,
            "hearing_versions_deleted": list(deleted),
        }
        summary = full_run_said(self.when, remake, in_set, branchs, against, not_scored, home_shelf_bytes, deleted)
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
        """Keeps the Quick look that played `firsts` on its branch's side and `main`'s, as `fresh` holds them, or that
        played nothing, Unchanged, as nothing the Bench plays changed. Its results file holds what each side played
        with, whether main's scores were played or reused, each measure main's code doesn't have yet (ADR 75), and each
        clip's measures on both sides, or why it wasn't scored, and whether it got better; its summary says it as
        `quick_look_said` words it."""
        named = {"quick_look": True, **self._naming()}
        if isinstance(fresh, Unchanged):
            return self._kept(
                {**named, "nothing_the_bench_plays_changed": True},
                quick_look_said(self.branch, self.when, fresh, self.folder),
            )
        mains_side, branchs_side = fresh.sides[main], fresh.sides[self.branch]
        clips = [
            LookedAtClip(clip.scenario, clip.name, mains_side.played[clip.name], branchs_side.played[clip.name])
            for clip in firsts
        ]
        results = {
            **named,
            "played_with": branchs_side.played_with,
            "main": {
                "played_with": mains_side.played_with,
                "scores": _scores(mains_side.kept),
                "not_measured": [measure.name for measure in not_measured(clip.main for clip in clips)],
            },
            "scenarios": [
                {
                    "scenario": clip.scenario,
                    "test_clip": clip.name,
                    "main": _outcome_as_results(clip.main),
                    "branch": _outcome_as_results(clip.branch),
                    "better": clip.better,
                }
                for clip in clips
            ],
        }
        return self._kept(results, quick_look_said(self.branch, self.when, clips, self.folder))


def _scored(
    name: str, side: FreshSide, scenarios: Sequence[Recipe], clips: Sequence[TestClip]
) -> tuple[ScoredSide, list[NotScored]]:
    """The side named `name`, as its fresh scores `side` played it, with each Scenario's results from how its clips
    played, and the clips it didn't score and why."""
    results = []
    unscored = []
    for recipe in scenarios:
        scored = []
        for clip in clips:
            if clip.scenario != recipe.scenario:
                continue
            match side.played[clip.name]:
                case Unheard(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=False))
                case Unscored(why):
                    unscored.append(NotScored(clip.name, clip.scenario, name, why, bench_bug=True))
                case ClipResult() as result:
                    scored.append(result)
        results.append(ScenarioResult.of(recipe.scenario, scored))
    return ScoredSide(name, side.played, side.clips_remade, results, side.kept), unscored


def _section(side: ScoredSide, fresh: Fresh, in_set: int, mains: bool) -> dict[str, object]:
    """`side`'s section of a full run's results file, as `_kept_by` reads it back; `mains` when it is main's. It says
    what the side played with, as `fresh` holds it, and every kind of Card that heard a clip it scored; its share of
    the remake, of the `in_set` Test clips in the set, and whether its scores were played or reused; its Scenarios'
    scores, as `ScenarioResult.as_results` writes them; for main's side, each measure its code doesn't have yet
    (ADR 75); and its label, null when it isn't kept."""
    cards = sorted({outcome.card for outcome in side.played.values() if isinstance(outcome, ClipResult)})
    return {
        "played_with": {**fresh.sides[side.name].played_with, "cards": cards},
        "remake": _remake_as_results(fresh.remake, side.clips_remade, in_set),
        "scores": _scores(side.kept),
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
    }


def _kept_by(results: Any) -> tuple[str, list[KeptSide]]:
    """When the run whose results file holds `results` ran, and every side it kept, as `mains_kept_scores` reads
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
        kept.append(KeptSide(Played(played_with, clips, frozenset(label.code), frozenset()), label))
    return ran_at, kept


def _read_scores(side: Mapping[str, Any]) -> dict[str, ClipResult]:
    """Each scored clip's result, by its name, from a side's section as `_section` wrote it, by any version of this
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


def _scores(kept: Kept) -> str:
    """Whether a side kept as `kept` was played in its run or reused, Main's kept scores (ADR 72), as its results file
    says it."""
    match kept:
        case Reused():
            return "reused"
        case Labelled() | Unlabelled() | Edited():
            return "played"


def _remake_as_results(remake: Receipt | None, remade: int, in_set: int) -> dict[str, object] | None:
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


def _comparison_as_results(compared: ScenarioComparison) -> dict[str, object]:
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
