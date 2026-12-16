"""A Translation side's results, as it keeps them and as the comparison and noise marks read them back:
their layout is known here alone. The Metrics, Latency, Erasure and the Quality estimate, are read from what readers'
screens showed and when, with no limits; each stretch keeps the raw values they are read from, so a side's Metrics can
be read again from any of its stretches, as reshuffling them does."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell import languages
from voicewell.benchmark.metric import Figures, median_and_slowest
from voicewell.benchmark.viewer_file import ViewerClause, ViewerReader, ViewerReading, ViewerStretch
from voicewell.benchmark.translation.playing import Played, ShownClause
from voicewell.benchmark.translation.remembered_estimates import RememberedEstimates
from voicewell.benchmark.translation.mistakes import Tally
from voicewell.bubbles.translator.replay import Replay

# Latency: how long after its words were said each Clause first appeared, median and the slowest one in ten.
LATENCY = "Latency"
# Erasure: visible characters of the Reading language taken back from the screen per 100 shown, spaces not counted.
ERASURE = "Erasure"
# The Quality estimate: the mean error by meaning of the Clauses as they first appeared, initial, and as they ended,
# final.
QUALITY_ESTIMATE = "Quality estimate"
# Each figure of the Metrics, as `<Metric>.<figure>`, as the owner is told it, and in what unit.
FIGURES_SAID = (
    (f"{LATENCY}.median_s", "Latency, median", " s"),
    (f"{LATENCY}.slowest_s", "Latency, slowest 1 in 10", " s"),
    (f"{ERASURE}.per_100_characters", "Erasure, characters taken back per 100 shown", ""),
    (f"{QUALITY_ESTIMATE}.first", "Quality estimate, initial", ""),
    (f"{QUALITY_ESTIMATE}.final", "Quality estimate, final", ""),
)
_REQUESTS = "Translation requests"
_ESTIMATES = "Quality estimates"
_HAIKU = "Haiku"
_STRETCHES = "stretches"
# The figures of the whole side the comparison says on lines of their own, as `<name>.<figure>`, beside the Metrics'.
SAID_APART = frozenset(
    {figure for figure, _, _ in FIGURES_SAID}
    | {f"{_REQUESTS}.{each}" for each in ("fresh", "remembered", "failed")}
    | {f"{_HAIKU}.dollars", f"{_ESTIMATES}.fresh", f"{_ESTIMATES}.remembered"}
)

# Gives each pair of words said and the Clause read from them its Quality estimate, in order.
type Estimating = Callable[[Sequence[tuple[str, str]]], list[float]]


@dataclass(frozen=True)
class Requested:
    """How a side sent Haiku Translation requests: those `fresh` and `remembered`, the fresh ones given no reply,
    `failed`, and what the fresh ones cost, in US `dollars`."""

    fresh: int
    remembered: int
    failed: int
    dollars: float


@dataclass(frozen=True)
class Estimated:
    """How a side had its Clauses' Quality estimates made: the different pairs estimated `fresh`, and those
    `remembered`."""

    fresh: int
    remembered: int


def side_results(plays: Sequence[Played], asking: Replay, estimating: RememberedEstimates) -> dict[str, Any]:
    """A side's results, as it keeps them, of `plays`, requested of Haiku through `asking` and estimated by
    `estimating`, which is asked only now."""
    kept = kept_stretches(plays, estimating.estimates)
    seconds = sum(play.stretch.end_s - play.stretch.start_s for play in plays)
    requests = sum(play.requests for play in plays)
    made_up = Tally()
    for play in plays:
        made_up.add(play.mistakes)
    return {
        **measured(kept),
        _REQUESTS: {
            "requests": requests,
            "fresh": asking.fresh,
            "remembered": asking.remembered,
            "failed": asking.failed,
            "unseen": sum(play.unseen for play in plays),
            "per_minute": round(60 * requests / seconds, 2) if seconds else None,
        },
        _ESTIMATES: {"fresh": estimating.fresh, "remembered": estimating.remembered},
        _HAIKU: {"dollars": round(sum(play.cents for play in plays) / 100, 4)},
        "Played": {"seconds": round(seconds, 2)},
        "Made-up hearing": made_up.figures(),
        _STRETCHES: kept,
    }


def is_translation(results: dict[str, Any]) -> bool:
    """Whether `results`, a side's, are a Translation side's."""
    return _STRETCHES in results


def stretches_of(results: dict[str, Any]) -> list[dict[str, Any]]:
    """A side's stretches, as kept_stretches keeps them."""
    stretches: list[dict[str, Any]] = results[_STRETCHES]
    return stretches


def place(stretch: dict[str, Any]) -> tuple[Any, ...]:
    """Where a kept stretch was played: its meeting, from and to, and the utterances picked in it."""
    return stretch["meeting"], stretch["from_s"], stretch["to_s"], stretch["utterances"]


def played_from(results: dict[str, Any]) -> tuple[int, int]:
    """How many meetings a side's stretches were played from, and how many picked utterances they hold."""
    stretches = stretches_of(results)
    return len({stretch["meeting"] for stretch in stretches}), sum(len(stretch["utterances"]) for stretch in stretches)


def requested(results: dict[str, Any]) -> Requested:
    """How a side sent Haiku Translation requests."""
    requests = results[_REQUESTS]
    return Requested(requests["fresh"], requests["remembered"], requests["failed"], results[_HAIKU]["dollars"])


def estimated(results: dict[str, Any]) -> Estimated:
    """How a side had its Clauses' Quality estimates made."""
    return Estimated(results[_ESTIMATES]["fresh"], results[_ESTIMATES]["remembered"])


def kept_stretches(plays: Sequence[Played], estimating: Estimating) -> list[dict[str, Any]]:
    """Each of `plays` as its stretch is kept: where it was played from, and the raw values the Metrics read, each
    Clause as it first appeared and at the end estimated by `estimating`, asked once for all of them."""
    shown = [_shown(play) for play in plays]
    pairs = [(clause.said, clause.read) for first, final, _, _ in shown for clause in (*first, *final)]
    estimates = iter(estimating(pairs))
    kept = []
    for play, (first, final, characters, taken_back) in zip(plays, shown, strict=True):
        stretch = play.stretch
        kept.append(
            {
                "meeting": stretch.meeting.name,
                "from_s": round(stretch.start_s, 2),
                "to_s": round(stretch.end_s, 2),
                "utterances": list(stretch.utterances),
                "first_clauses": [
                    {
                        "said": clause.said,
                        "read": clause.read,
                        "latency_s": round(at - clause.said_by, 3),
                        "quality_estimate": round(next(estimates), 4),
                    }
                    for clause, at in first.items()
                ],
                "final_clauses": [
                    {"said": clause.said, "read": clause.read, "quality_estimate": round(next(estimates), 4)}
                    for clause in final
                ],
                "characters_shown": characters,
                "characters_taken_back": taken_back,
            }
        )
    return kept


def viewed_stretches(
    plays: Sequence[Played], kept: Sequence[dict[str, Any]], spoken: str, reading: str
) -> tuple[ViewerStretch, ...]:
    """Each of `plays`, of `spoken` read in `reading`, as the Viewer shows it beside `kept`, as kept_stretches keeps it:
    each Clause as it first appeared, in the order said, with its Latency and Quality estimate, and its reader's sends."""
    return tuple(
        ViewerStretch(
            # Its meeting and from, alike on both sides; a whole second said without its ".0".
            f"{stretch['meeting']} {repr(stretch['from_s']).removesuffix('.0')}",
            stretch["meeting"],
            stretch["from_s"],
            stretch["to_s"],
            tuple(stretch["utterances"]),
            tuple(
                sorted(
                    (
                        ViewerClause(
                            spoken,
                            each["said"],
                            round(clause.said_by, 3),
                            (ViewerReading(reading, each["read"], at, each["latency_s"], each["quality_estimate"]),),
                        )
                        for (clause, at), each in zip(_shown(play)[0].items(), stretch["first_clauses"], strict=True)
                    ),
                    key=lambda clause: clause.said_s,
                )
            ),
            (ViewerReader(spoken, reading, play.received),),
        )
        for play, stretch in zip(plays, kept, strict=True)
    )


def measured(stretches: Sequence[dict[str, Any]]) -> dict[str, Figures]:
    """Each Metric, by its name, read from `stretches` as kept_stretches keeps them."""
    first = [clause for stretch in stretches for clause in stretch["first_clauses"]]
    final = [clause for stretch in stretches for clause in stretch["final_clauses"]]
    shown = sum(stretch["characters_shown"] for stretch in stretches)
    taken_back = sum(stretch["characters_taken_back"] for stretch in stretches)
    return {
        LATENCY: median_and_slowest([clause["latency_s"] for clause in first]),
        ERASURE: {"per_100_characters": round(100 * taken_back / shown, 2) if shown else None},
        QUALITY_ESTIMATE: {"first": _mean(first), "final": _mean(final)},
    }


def _mean(clauses: Sequence[dict[str, Any]]) -> float | None:
    return round(float(np.mean([clause["quality_estimate"] for clause in clauses])), 4) if clauses else None


def _shown(play: Played) -> tuple[dict[ShownClause, float], tuple[ShownClause, ...], int, int]:
    """Of one stretch's screens: each Clause as it first appeared, with when, in seconds of the stretch; the Clauses as
    they were at the end; and the visible characters of the Reading language shown and taken back."""
    first: dict[ShownClause, float] = {}
    showing: set[ShownClause] = set()
    shown = taken_back = 0
    for screen in play.screens:
        now = set(screen.clauses)
        shown += sum(_characters(clause) for clause in now - showing)
        taken_back += sum(_characters(clause) for clause in showing - now)
        for clause in screen.clauses:
            first.setdefault(clause, screen.at)
        showing = now
    return first, play.screens[-1].clauses, shown, taken_back


def _characters(clause: ShownClause) -> int:
    """The visible characters of `clause`'s translation."""
    return languages.visible_characters(clause.read)
