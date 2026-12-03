"""The results file: what a Bench run found, a full run or a Quick look alike, kept in its Report's folder for agents,
and the one module that knows its layout, both ways, down to each Scenario's and each Test clip's results. It writes
every results file, in one layout whose number it carries (`LAYOUT`), with the names of the Measures this code scores
and which Test clips the run chose, and reads back the main's result a past run kept (`mains_result_in`). A file in
any other layout, or that isn't a results file at all, is never read, nor is the main's result in one holding other
Measures than this code scores: it isn't reused, and the run plays main instead and says why (ADR 142). It lays out
what Findings found, so it sits beside the Report rather than in Sides, which is handed main's newest result as read
here and never reads the file itself.

A results file holds each side once: the branch's at the top, main's under `main`, each with what it played with,
its share of the remake, its Scenarios' scores and each clip's, the measures its code doesn't have yet, whether its
scores were played or reused, and whether they are kept as main's newest result. Beside them, what the run found:
each clip not scored and why, on either side, and each Scenario's comparison with main.

Whoever changes the layout raises `LAYOUT` by one in the same change; a Measure added or removed changes the names
each file carries."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.bench.findings import Found, MarkedMove, Move, NotOnMain, ScenarioComparison, ScoredSide
from voicewell.bench.replaying import (
    MAIN,
    MEASURES,
    ClipResult,
    Kept,
    KeptAsMains,
    Measure,
    NotKept,
    Played,
    Remade,
    Reused,
    ScenarioResult,
    Unheard,
    Unplayable,
    Unscored,
    WayOfHearing,
    not_measured,
)
from voicewell.bench.run_record import Clips, NoMainsResult
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file, in its Report's folder.
RESULTS = "results.json"
# The layout every results file is written in, and the only one read back. Raised by one whenever the layout changes.
LAYOUT = 6
# The names of the Measures this code scores, in order, which every results file carries and must carry to be read.
_MEASURES_HELD = [measure.name for measure in MEASURES]
# Which Test clips a run chose, as its results file says it.
_CLIPS_WRITTEN = {Clips.EVERY_CLIP: "every clip", Clips.FIRST_OF_EACH_SCENARIO: "the first clip of each Scenario"}


@dataclass(frozen=True)
class Naming:
    """What names a run in its results file: its `branch`, when it ran, `ran_at`, and the set it played, kept under
    `test_clip_set`, of which it chose `clips`."""

    branch: str
    ran_at: datetime
    test_clip_set: str
    clips: Clips

    def _as_results(self) -> dict[str, object]:
        """The run's naming as its results file holds it, with the layout it is written in."""
        return {
            "layout": LAYOUT,
            "measures": _MEASURES_HELD,
            "branch": self.branch,
            "ran_at": self.ran_at.isoformat(),
            "test_clip_set": self.test_clip_set,
            "clips": _CLIPS_WRITTEN[self.clips],
        }


def write(folder: Path, results: dict[str, object]) -> None:
    """Writes `results`, as one of this module's layouts gives it, as the results file in `folder`."""
    (folder / RESULTS).write_text(json.dumps(results, indent=1))


def results(naming: Naming, found: Found, home_shelf_bytes: int, deleted: Sequence[WayOfHearing]) -> dict[str, object]:
    """The results file of the run named by `naming`, as it `found` them: each side once, as the module says, its
    clips' largest place gaps against the limit (ADR 141) and its remake's cost to the cent (ADR 132); each Scenario's
    comparison with main; each clip not scored and why; how many bytes the Home shelf holds, `home_shelf_bytes`; and
    each way of hearing `deleted` from it, as a version of Recorded hearings (ADR 120)."""
    main, remake, played = found.main, found.remake, found.played
    return {
        **naming._as_results(),
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        **_side(found.branch, remake, played),
        "main": _side(main.side, remake, played),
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
        "comparison": {"scenarios": [_comparison_as_results(compared) for compared in main.comparison]},
        "home_shelf_bytes": home_shelf_bytes,
        "hearing_versions_deleted": list(deleted),
    }


@dataclass(frozen=True)
class MainsResult:
    """Main's side as a past run that played main's code kept it, of the Test clips it chose, `clips`, on the set kept
    under `test_clip_set`: how it `played`; or, when the run's code had other Measures than this code scores, that it
    was MADE_WITH_OTHER_MEASURES, so it can't be read."""

    clips: Clips
    test_clip_set: str
    played: Played | NoMainsResult


def mains_result_in(folder: Path) -> MainsResult | NoMainsResult | None:
    """Main's side as the run whose Report's folder is `folder` kept it, as its results file holds it, of the clips the
    run played; None when the folder holds no results file, as a run that stopped keeps none, or that run kept no
    main's result, as it reused main's newest result, or named a kind of Card, or left a clip of main's unheard;
    IN_AN_OLDER_LAYOUT when the file isn't in `LAYOUT`."""
    if not (folder / RESULTS).is_file():
        return None
    try:
        results = json.loads((folder / RESULTS).read_bytes())
    # What isn't valid text or JSON is no results file of this layout.
    except ValueError:
        return NoMainsResult.IN_AN_OLDER_LAYOUT
    if not isinstance(results, dict) or results.get("layout") != LAYOUT:
        return NoMainsResult.IN_AN_OLDER_LAYOUT
    main = results["main"]
    if not main["kept_as_mains_newest_result"]:
        return None
    clips = next(clips for clips, written in _CLIPS_WRITTEN.items() if written == results["clips"])
    if results["measures"] != _MEASURES_HELD:
        return MainsResult(clips, results["test_clip_set"], NoMainsResult.MADE_WITH_OTHER_MEASURES)
    return MainsResult(clips, results["test_clip_set"], _side_read(main, results["not_scored"]))


def _side(side: ScoredSide, remake: Remade | None, played: int) -> dict[str, object]:
    """`side`'s part of a results file, of the `played` Test clips the run played: what it played with, and
    every kind of Card that heard a clip it scored; its share of the run's `remake`; whether its scores were
    played or reused; its Scenarios' scores, as `_scenario_as_results` writes them; each measure its code doesn't
    have yet (ADR 142); and whether its scores are kept as main's newest result."""
    cards = sorted({outcome.card for outcome in side.played.values() if isinstance(outcome, ClipResult)})
    return {
        "played_with": {**side.played_with, "cards": cards},
        "remake": _remake_as_results(remake, side.clips_remade, played),
        "scores": _scores(side.kept),
        "scenarios": [_scenario_as_results(scenario) for scenario in side.scenarios],
        "not_measured": [measure.name for measure in not_measured(side.played.values())],
        "kept_as_mains_newest_result": isinstance(side.kept, KeptAsMains),
    }


def _side_read(side: dict[str, Any], not_scored: list[dict[str, Any]]) -> Played:
    """How main's newest result, main's side, played, as `_side` wrote it, with the clips of `not_scored` that are its
    own: each scored clip as its Scenario holds it, and each clip not scored as Unscored, as main's newest result has
    no clip unheard. It played from no way of hearing now."""
    unmeasured = tuple(measure for measure in MEASURES if measure.name in side["not_measured"])
    clips: dict[str, ClipResult | Unheard | Unscored] = {
        clip["name"]: _clip_read(clip, unmeasured) for scenario in side["scenarios"] for clip in scenario["test_clips"]
    }
    clips |= {clip["name"]: Unscored(clip["why"]) for clip in not_scored if clip["side"] == MAIN}
    played_with = {key: value for key, value in side["played_with"].items() if key != "cards"}
    return Played(played_with, clips, frozenset())


def _remake_as_results(remake: Remade | None, remade: int, played: int) -> dict[str, object] | None:
    """The run's `remake`, as one side's part of the results file holds it: how many Test clips it remade for that
    side, `remade`, of the `played` Test clips the run played, then the whole rental, its dollars to the cent as text;
    None when there was no remake."""
    if remake is None:
        return None
    receipt = remake.receipt
    return {
        "test_clips_remade": remade,
        "test_clips": played,
        "gpus": receipt.gpus,
        "cost_dollars": f"{receipt.cost:.2f}",
        "runpod_billed_dollars_so_far": f"{receipt.billed_so_far:.2f}",
        "quote_dollars": f"{receipt.quote:.2f}",
        "stopped_at_its_quote": receipt.stopped_at_its_quote,
        "runpod_logs_not_kept": list(receipt.runpod_logs_not_kept),
    }


def _scores(kept: Kept) -> str:
    """Whether a side kept as `kept` was played in its run, reused from main's newest result or not played, as main's
    code couldn't play the set, as its results file says it."""
    match kept:
        case Reused():
            return "reused"
        case Unplayable():
            return "not played"
        case KeptAsMains() | NotKept():
            return "played"


def _comparison_as_results(compared: ScenarioComparison) -> dict[str, object]:
    """One Scenario's comparison as the results file holds it: each measure's move, main's mean and the branch's and
    the difference, with its 95% range and whether it is real when it is marked (ADR 142), main's and the difference
    null when main's code doesn't have the measure yet (ADR 142), or null when no clip had it on both sides."""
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


def _scenario_as_results(scenario: ScenarioResult) -> dict[str, object]:
    """One Scenario's results as a results file holds them: each measure's mean, each count totalled, and each clip's
    results as `_clip_as_results` writes them."""
    return {
        "scenario": scenario.scenario,
        **{measure.name: value for measure, value in scenario.means.items()},
        **scenario.totals,
        "test_clips": [_clip_as_results(clip) for clip in scenario.test_clips],
    }


def _clip_as_results(clip: ClipResult) -> dict[str, object]:
    """One Test clip's results as a results file holds them, each measure not measured, and each count behind it, as
    null (ADR 142)."""
    return {
        "name": clip.name,
        **{measure.name: value for measure, value in clip.measures.items()},
        "words_said": clip.words_said,
        **clip.counts,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
    }


def _clip_read(written: dict[str, Any], not_measured: tuple[Measure, ...]) -> ClipResult:
    """One Test clip's results as `_clip_as_results` `written` them, by code with this code's Measures, each of
    `not_measured` not measured."""
    return ClipResult(
        name=written["name"],
        measures={measure: written[measure.name] for measure in MEASURES},
        words_said=written["words_said"],
        counts={count: written[count] for measure in MEASURES for count in measure.counts},
        largest_place_gap_samples=written["largest_place_gap_samples"],
        place_gap_warning=written["place_gap_warning"],
        card=written["card"],
        not_measured=not_measured,
    )
