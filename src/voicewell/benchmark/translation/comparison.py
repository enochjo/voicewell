"""The comparison of a Translation run's two sides, for one Language pair: for agents, only what moved, pointing at
both results files; for the owner, about six plain sentences, each figure's own line with its before → after number,
marked within or beyond noise, with how long the run took and what the Translation benchmark can't see."""

import re
from typing import Any

from voicewell.benchmark.metric import moved, number_said
from voicewell.benchmark.plan import BenchmarkPlan
from voicewell.benchmark.run_folder import Before
from voicewell.benchmark.translation.noise import marked
from voicewell.benchmark.translation.results import (
    FIGURES_SAID,
    SAID_APART,
    estimated,
    played_from,
    requested,
)

# What the Translation benchmark can't see, as ADR 170 names its losses.
_TRANSLATION_UNSEEN = (
    "- What the Translation benchmark can't see: how the translator uses long memory, a faster or slower translator, a single wrong "
    "number or name, a slight lean toward textbook Korean order, invented content as its own count, and hearing "
    "getting worse."
)
# More moved figures than this are left to comparison.json, so the sentence stays short.
_MOST_SAID = 4
_TITLE = re.compile(r"^# (.+)$", re.MULTILINE)


def compared(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Every figure differing between `before` and `after`, each marked within or beyond noise."""
    return {
        "whole_side": moved(_whole_side(before), _whole_side(after)),
        "figures": marked(before, after),
    }


def said(
    plan: BenchmarkPlan,
    before: dict[str, Any],
    after: dict[str, Any],
    comparison: dict[str, Any],
    where: Before,
    took_seconds: float,
) -> str:
    """For the owner: what the run compared, a line on each figure, then what else moved, where before came from,
    `where`, and how long the run took, `took_seconds`."""
    titled = _TITLE.search(plan.file.read_text())
    title = titled.group(1) if titled else plan.name
    lines = _translation_said(plan, title, after, comparison)
    lines.append(f"- {_also_moved(comparison)}")
    lines += where.said("utterances")
    lines.append(
        "- The transcripts' words were played on both sides with the same made-up mistakes, so a difference "
        "comes from the code, or from Haiku answering a little differently each time."
    )
    lines.append(
        f"- The run took {round(took_seconds):d} s, {round(after['took_seconds']):d} s of it playing and scoring after."
    )
    requests = requested(after)
    lines.append(
        f"- After sent Haiku {requests.fresh} Translation requests fresh, for ${number_said(requests.dollars)}, and "
        f"answered {requests.remembered} from remembered replies."
    )
    failed_before = requested(before).failed
    if failed_before or requests.failed:
        lines.append(
            f"- Haiku gave no reply to {failed_before} of before's fresh requests and {requests.failed} of after's; their "
            "words waited for the next request, so showed later."
        )
    estimates = estimated(after)
    loaded = ", so it wasn't loaded," if not estimates.fresh else ","
    lines.append(
        f"- The Quality estimate model estimated {estimates.fresh} Clauses fresh for after{loaded} and took "
        f"{estimates.remembered} Quality estimates from earlier runs."
    )
    lines.append(_TRANSLATION_UNSEEN)
    return "\n".join(lines) + "\n"


def _translation_said(plan: BenchmarkPlan, title: str, after: dict[str, Any], comparison: dict[str, Any]) -> list[str]:
    """A Translation run's first lines: what it played, then a line on each figure, before → after with the change,
    marked within or beyond noise beside the range chance alone gives."""
    meetings, picked = played_from(after)
    counts = f"{meetings} meeting{'s' * (meetings != 1)}, {picked} utterances picked carrying {' + '.join(plan.labels)}"
    lines = [f"**{title}** ({counts}, every utterance played around them scored)", ""]
    for figure, name, unit in FIGURES_SAID:
        mark = comparison["figures"].get(figure, {})
        line = f"- {name}: {number_said(mark.get('before'))}{unit} → {number_said(mark.get('after'))}{unit}"
        if "range" in mark:
            low, high = mark["range"]
            where = "within" if mark["within_noise"] else "beyond"
            line += (
                f" ({_signed(mark['change'])}{unit}), {where} noise (chance alone: {_signed(low)} to {_signed(high)})"
            )
        lines.append(f"{line}.")
    return lines


def _signed(value: float) -> str:
    """`value` as a change is said: with its sign, a minus being a true one, and none on zero."""
    said = number_said(abs(value))
    return said if said == "0" else f"{'+' if value > 0 else '−'}{said}"


def _whole_side(results: dict[str, Any]) -> dict[str, Any]:
    """Figures of the whole side, as the Translation benchmark keeps them."""
    return {name: value for name, value in results.items() if isinstance(value, dict)}


def _also_moved(comparison: dict[str, Any]) -> str:
    moved = [
        f"{figure.replace('.', ' ').replace('_', ' ')} {number_said(change['before'])} → {number_said(change['after'])}"
        for figure, change in comparison["whole_side"].items()
        if figure not in SAID_APART
    ]
    if not moved:
        return "No other figure moved."
    more = len(moved) - _MOST_SAID
    return f"Also moved: {'; '.join(moved[:_MOST_SAID])}{f'; and {more} more in comparison.json' if more > 0 else ''}."
