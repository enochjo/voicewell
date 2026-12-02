"""The results file: what a Bench run or Quick look found, kept in its Report's folder for agents, and the one module
that knows its layout, both ways, down to each Scenario's and each Test clip's results. It writes every results file,
in one layout whose number it carries (`LAYOUT`), with the names of the Measures this code scores, and reads back the
main's result a past full run or Quick look kept (`mains_result_in`). A file in any other layout, or holding other
Measures than this code scores, or that isn't a results file at all, is never read: its main's result isn't reused,
and the run plays main instead and says why (ADR 142). It lays out what Findings found, so it sits beside the Report
rather than in Sides, which is handed main's newest result as read here and never reads the file itself.

A full run's results file holds each side it played once: the branch's at the top, main's under `main`, each with what
it played with, its share of the remake, its Scenarios' scores and each clip's, the measures its code doesn't have
yet, whether its scores were played or reused, and whether they are kept as main's newest result. Beside them, what
the run found: each clip not scored and why, on either side, and each Scenario's comparison with main.

A Quick look's results file holds what the branch played with, main's side under `main`, with what it played with,
whether its scores were played or reused, the measures its code doesn't have yet, and whether they are kept as main's
newest result; and each Scenario's clip it looked at, with its measures on both sides.

Whoever changes the layout raises `LAYOUT` by one in the same change; a Measure added or removed changes the names
each file carries."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.bench.findings import (
    FullRunFound,
    LookedAtClip,
    MarkedMove,
    Move,
    NotOnMain,
    QuickLookFound,
    ScenarioComparison,
    ScoredSide,
)
from voicewell.bench.replaying import (
    MAIN,
    MEASURES,
    Remade,
    ClipResult,
    Kept,
    KeptAsMains,
    Measure,
    NoMainsResult,
    NotKept,
    NotMainsLatest,
    Played,
    Reused,
    ScenarioResult,
    Unheard,
    Unscored,
    WayOfHearing,
    not_measured,
)
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# A run's results file, in its Report's folder.
RESULTS = "results.json"
# The layout every results file is written in, and the only one read back. Raised by one whenever the layout changes.
LAYOUT = 4
# The names of the Measures this code scores, in order, which every results file carries and must carry to be read.
_MEASURES_HELD = [measure.name for measure in MEASURES]


@dataclass(frozen=True)
class Naming:
    """What names a run in its results file: its `branch`, when it ran, `ran_at`, and the set it played, kept under
    `test_clip_set`."""

    branch: str
    ran_at: datetime
    test_clip_set: str

    def _as_results(self) -> dict[str, object]:
        """The run's naming as its results file holds it, with the layout it is written in."""
        return {
            "layout": LAYOUT,
            "measures": _MEASURES_HELD,
            "branch": self.branch,
            "ran_at": self.ran_at.isoformat(),
            "test_clip_set": self.test_clip_set,
        }


def write(folder: Path, results: dict[str, object]) -> None:
    """Writes `results`, as one of this module's layouts gives it, as the results file in `folder`."""
    (folder / RESULTS).write_text(json.dumps(results, indent=1))


def full_run(
    naming: Naming, found: FullRunFound, home_shelf_bytes: int, deleted: Sequence[WayOfHearing]
) -> dict[str, object]:
    """The results file of the full run named by `naming`, as it `found` them: each side once, as the module says, its clips' largest place gaps against the limit (ADR 141) and
    its remake's cost to the cent (ADR 132); each Scenario's comparison with main, null when main didn't play; each clip
    not scored and why; how many bytes the Home shelf holds, `home_shelf_bytes`; and each way of hearing `deleted`
    from it, as a version of Recorded hearings (ADR 120)."""
    main, remake, in_set = found.main, found.remake, found.in_set
    return {
        **naming._as_results(),
        "place_limit_samples": PLACE_LIMIT_SAMPLES,
        **_side(found.branch, remake, in_set),
        "main": None if main is None else {"played": main.side.name, **_side(main.side, remake, in_set)},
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
        if main is None
        else {"scenarios": [_comparison_as_results(compared) for compared in main.comparison]},
        "home_shelf_bytes": home_shelf_bytes,
        "hearing_versions_deleted": list(deleted),
    }


def quick_look(naming: Naming, found: QuickLookFound) -> dict[str, object]:
    """The results file of the Quick look named by `naming`, as it `found` them, main's side beside the branch's: what each side played with, whether main's scores were played or reused, each measure
    main's code doesn't have yet (ADR 142), and whether they are kept as main's newest result; and each clip's measures
    on both sides, or why it wasn't scored, and whether it got better."""
    return {
        "quick_look": True,
        **naming._as_results(),
        "played_with": found.played_with,
        "main": {
            "played_with": found.mains_played_with,
            "scores": _scores(found.mains_kept),
            "not_measured": [measure.name for measure in found.not_on_main],
            "kept_as_mains_newest_result": isinstance(found.mains_kept, KeptAsMains),
        },
        "scenarios": [_looked_at_as_results(clip) for clip in found.clips],
    }


@dataclass(frozen=True)
class MainsResult:
    """Main's side as a past full run or Quick look that played main's code kept it: how it `played`, on the set kept
    under `test_clip_set`."""

    test_clip_set: str
    played: Played


def mains_result_in(folder: Path) -> MainsResult | NoMainsResult | None:
    """Main's side as the full run or Quick look whose Report's folder is `folder` kept it, as its results file holds
    it, a Quick look's holding only the clips it looked at; None when that run kept none, as it played main's code on
    no side, or reused main's newest result, or named a kind of Card, or left a clip of main's unheard; and why it
    can't be read, as NoMainsResult, when that file isn't in `LAYOUT`, or kept one made by code with other Measures
    than this code scores."""
    try:
        results = json.loads((folder / RESULTS).read_bytes())
    # What isn't valid text or JSON is no results file of this layout.
    except ValueError:
        return NoMainsResult.IN_AN_OLDER_LAYOUT
    if not isinstance(results, dict) or results.get("layout") != LAYOUT:
        return NoMainsResult.IN_AN_OLDER_LAYOUT
    if results.get("quick_look"):
        sides = [(MAIN, results["main"])]
    else:
        sides = [(results["branch"], results)]
        if results["main"] is not None:
            sides.append((results["main"]["played"], results["main"]))
    kept = next(((name, side) for name, side in sides if side["kept_as_mains_newest_result"]), None)
    if kept is None:
        return None
    if results["measures"] != _MEASURES_HELD:
        return NoMainsResult.MADE_WITH_OTHER_MEASURES
    name, side = kept
    if results.get("quick_look"):
        return MainsResult(results["test_clip_set"], _looked_at_read(side, results["scenarios"]))
    return MainsResult(results["test_clip_set"], _side_read(name, side, results["not_scored"]))


def _side(side: ScoredSide, remake: Remade | None, in_set: int) -> dict[str, object]:
    """`side`'s part of a full run's results file, of the `in_set` Test clips in the set: what it played with, and
    every kind of Card that heard a clip it scored; its share of the run's `remake`; whether its scores were
    played or reused; its Scenarios' scores, as `_scenario_as_results` writes them; each measure its code doesn't
    have yet (ADR 142); and whether its scores are kept as main's newest result."""
    cards = sorted({outcome.card for outcome in side.played.values() if isinstance(outcome, ClipResult)})
    return {
        "played_with": {**side.played_with, "cards": cards},
        "remake": _remake_as_results(remake, side.clips_remade, in_set),
        "scores": _scores(side.kept),
        "scenarios": [_scenario_as_results(scenario) for scenario in side.scenarios],
        "not_measured": [measure.name for measure in not_measured(side.played.values())],
        "kept_as_mains_newest_result": isinstance(side.kept, KeptAsMains),
    }


def _side_read(name: str, side: dict[str, Any], not_scored: list[dict[str, Any]]) -> Played:
    """How main's newest result, the side named `name`, played, as `_side` wrote it, with the clips of `not_scored`
    that are its own: each scored clip as its Scenario holds it, and each clip not scored as Unscored, as main's newest result has no
    clip unheard. It played from no way of hearing now."""
    scored = [clip for scenario in side["scenarios"] for clip in scenario["test_clips"]]
    unscored = {clip["name"]: clip["why"] for clip in not_scored if clip["side"] == name}
    played_with = {key: value for key, value in side["played_with"].items() if key != "cards"}
    return _played_read(played_with, side["not_measured"], {clip["name"]: clip for clip in scored}, unscored)


def _looked_at_read(main: dict[str, Any], scenarios: list[dict[str, Any]]) -> Played:
    """How main's side kept by a Quick look played, as `quick_look` wrote it, `main`, with each Scenario's clip it
    looked at, `scenarios`: each clip scored, or Unscored, as main's newest result has no clip unheard. It played from
    no way of hearing now."""
    scored = {clip["test_clip"]: clip["main"] for clip in scenarios if "why_not_scored" not in clip["main"]}
    unscored = {
        clip["test_clip"]: clip["main"]["why_not_scored"] for clip in scenarios if "why_not_scored" in clip["main"]
    }
    return _played_read(main["played_with"], main["not_measured"], scored, unscored)


def _played_read(
    played_with: dict[str, object],
    not_measured: list[str],
    scored: dict[str, dict[str, Any]],
    unscored: dict[str, str],
) -> Played:
    """How main's newest result played, as its results file holds it: what it `played_with`; each clip `scored`, by its
    name, as `_clip_as_results` wrote it, the measures named in `not_measured` not measured; and each clip `unscored`,
    by its name, with why. It played from no way of hearing now."""
    unmeasured = tuple(measure for measure in MEASURES if measure.name in not_measured)
    clips: dict[str, ClipResult | Unheard | Unscored] = {
        name: _clip_read(written, unmeasured) for name, written in scored.items()
    }
    clips |= {name: Unscored(why) for name, why in unscored.items()}
    return Played(played_with, clips, frozenset())


def _remake_as_results(remake: Remade | None, remade: int, in_set: int) -> dict[str, object] | None:
    """The run's `remake`, as one side's part of the results file holds it: how many Test clips it remade for that
    side, `remade`, of the `in_set` Test clips in the set, then the whole rental, its dollars to the cent as text; None
    when there was no remake."""
    if remake is None:
        return None
    receipt = remake.receipt
    return {
        "test_clips_remade": remade,
        "test_clips": in_set,
        "gpus": receipt.gpus,
        "cost_dollars": f"{receipt.cost:.2f}",
        "runpod_billed_dollars_so_far": f"{receipt.billed_so_far:.2f}",
        "quote_dollars": f"{receipt.quote:.2f}",
        "stopped_at_its_quote": receipt.stopped_at_its_quote,
        "runpod_logs_not_kept": list(receipt.runpod_logs_not_kept),
    }


def _scores(kept: Kept) -> str:
    """Whether a side kept as `kept` was played in its run or reused from main's newest result, as its results file
    says it."""
    match kept:
        case Reused():
            return "reused"
        case KeptAsMains() | NotKept() | NotMainsLatest():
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
        return _clip_as_results(outcome)
    return {"why_not_scored": outcome.why}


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
