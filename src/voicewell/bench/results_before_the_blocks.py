"""Results files as they were before a side's scores were kept as one block (#347): the one place that knows that older
layout, both ways. The Report still writes each side's section of a full run's results file in it (`section`), its
branch's at the top and main's beside it, so older code finds its kept scores (ADR 75); and reads Main's kept scores
back from a results file written before the blocks (`kept_before_the_block`), each section turned into the block it
stands for and read as `read_kept` reads a block. It sits outside Replaying, so a side's process never loads it and
editing it never makes main play again (ADR 72)."""

from collections.abc import Mapping
from typing import Any

from voicewell.bench.findings import ScoredSide
from voicewell.bench.fresh_scores import Fresh
from voicewell.bench.remaking import Remade
from voicewell.bench.replaying import ClipResult, Unreadable, read_kept
from voicewell.bench.replaying.mains_kept_scores import KeptSide
from voicewell.bench.replaying.measures import not_measured


def section(side: ScoredSide, fresh: Fresh, in_set: int, scores: str, label: object, mains: bool) -> dict[str, object]:
    """`side`'s section of a full run's results file, as results files before the blocks held it; `mains` when it is
    main's. It says what the side played with, as `fresh` holds it, and every kind of Card that heard a clip it scored;
    its share of the remake, of the `in_set` Test clips in the set, and whether its scores were played or reused,
    `scores`; its Scenarios' scores, as `ScenarioResult.as_results` writes them; for main's side, each measure its code
    doesn't have yet (ADR 75); and its `label`, as its block holds it."""
    cards = sorted({outcome.card for outcome in side.played.values() if isinstance(outcome, ClipResult)})
    return {
        "played_with": {**fresh.sides[side.name].played_with, "cards": cards},
        "remake": _remake_as_results(fresh.remake, side.clips_remade, in_set),
        "scores": scores,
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
        "label": label,
    }


def _remake_as_results(remake: Remade | None, remade: int, in_set: int) -> dict[str, object] | None:
    """The run's `remake`, as a section holds it for one side: how many Test clips it remade for that side, `remade`,
    of the `in_set` Test clips in the set, then the whole rental, its dollars to the cent as text; None when there was
    no remake."""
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


def kept_before_the_block(results: Any) -> list[KeptSide]:
    """Every side kept in `results`, a results file written before a side's scores were kept as one block (#347), its
    own side's first, each read as `read_kept` reads a block. Raises Unreadable when it lacks what such a results file
    holds."""
    every_side = []
    # A run's own side is its branch's, at the top of its results file, and main's beside it.
    for name, side in ((results.get("branch"), results), ("main", results.get("main"))):
        match side:
            case None:
                continue
            # Older results files, from before labels, kept no side.
            case dict() if side.get("label") is None:
                continue
            case {"label": dict(), "played_with": dict()}:
                pass
            case _:
                raise Unreadable(f"{name}'s side without its label")
        played, label = read_kept(_block_of(name, side, results))
        assert label is not None, "a side read with its label"
        every_side.append(KeptSide(played, label))
    return every_side


def _block_of(name: str, side: Mapping[str, Any], results: Mapping[str, Any]) -> dict[str, object]:
    """The block the section `side` of the side named `name` stands for, in a results file written before the blocks,
    `results`: its clips scored, each naming the measures its section lists as not measured, then each clip it didn't
    score as a Bench bug's, as a kept side has no clip unheard; the files its label holds as those it loaded; and what
    it played with, without the kinds of Card that heard its clips, which a block never held. Raises Unreadable when it
    lacks its Scenarios or clips, or lists what wasn't measured, or the clips not scored, as no results file wrote
    them."""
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
    clips: dict[str, object] = {}
    for scenario in scenarios:
        match scenario:
            case {"test_clips": list(scenario_clips)}:
                pass
            case _:
                raise Unreadable("a Scenario's scores without their clips")
        for clip in scenario_clips:
            match clip:
                case {"name": str(clip_name)}:
                    clips[clip_name] = {"scored": clip | listed}
                case _:
                    raise Unreadable(f"a Test clip's result written as {clip!r}")
    match results:
        case {"not_scored": list(not_scored)}:
            pass
        case _:
            raise Unreadable("no list of the clips not scored")
    for clip in not_scored:
        match clip:
            case {"side": str(side_name), "name": str(clip_name), "why": str(why)}:
                if side_name == name:
                    clips[clip_name] = {"unscored": why}
            case _:
                raise Unreadable(f"a clip not scored, written as {clip!r}")
    label = side["label"]
    return {
        "played_with": {key: value for key, value in side["played_with"].items() if key != "cards"},
        "loaded": sorted(label.get("code", {})),
        "clips": clips,
        "label": label,
    }
