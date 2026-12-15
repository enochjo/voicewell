"""A Translation side's results, as its results.json keeps them and as the comparison and noise marks read them back:
their layout is known here alone. The Measures, Lag, Erasure and the Meaning score, are read from what readers'
screens showed and when, with no limits; each stretch keeps the raw values they are read from, so a side's Measures can
be read again from any of its stretches, as reshuffling them does."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell import languages
from voicewell.bench.measure import Figures, typical_and_slowest
from voicewell.bench.watching_file import WatchedClause, WatchedReader, WatchedReading, WatchedStretch
from voicewell.bench.translation.playing import Played, ShownClause
from voicewell.bench.translation.remembered_scores import RememberedScores
from voicewell.bench.translation.mistakes import Tally
from voicewell.bubbles.translator.replay import Replay

# Lag: how long after its words were said each Clause first showed, typical and the slowest one in ten.
LAG = "Lag"
# Erasure: visible characters of the Reading language taken back from the screen per 100 shown, spaces left out.
ERASURE = "Erasure"
# The Meaning score: the mean error by meaning of the Clauses as first shown, and as finally shown.
MEANING_SCORE = "Meaning score"
# Each figure of the Measures, as `<Measure>.<figure>`, as the owner is told it, and in what unit.
FIGURES_SAID = (
    (f"{LAG}.typical_s", "Lag, typical", " s"),
    (f"{LAG}.slowest_s", "Lag, slowest 1 in 10", " s"),
    (f"{ERASURE}.per_100_characters", "Erasure, characters taken back per 100 shown", ""),
    (f"{MEANING_SCORE}.first_shown", "Meaning score, as first shown", ""),
    (f"{MEANING_SCORE}.finally_shown", "Meaning score, as finally shown", ""),
)
_ASKS = "Translation asks"
_SCORES = "Meaning scores"
_HAIKU = "Haiku"
_STRETCHES = "stretches"
# The figures of the whole side the comparison says on lines of their own, as `<name>.<figure>`, beside the Measures'.
SAID_APART = frozenset(
    {figure for figure, _, _ in FIGURES_SAID}
    | {f"{_ASKS}.{each}" for each in ("fresh", "remembered", "failed")}
    | {f"{_HAIKU}.dollars", f"{_SCORES}.fresh", f"{_SCORES}.remembered"}
)

# Scores each pair of words said and the Clause read from them by meaning, in order.
type Scoring = Callable[[Sequence[tuple[str, str]]], list[float]]


@dataclass(frozen=True)
class Asked:
    """How a side asked Haiku: its asks `fresh` and `remembered`, the fresh ones given no reply, `failed`, None from
    code older than that count, and what the fresh ones cost, in US `dollars`."""

    fresh: int
    remembered: int
    failed: int | None
    dollars: float


@dataclass(frozen=True)
class Scored:
    """How a side had its Clauses scored by meaning: the different pairs scored `fresh`, and those `remembered`."""

    fresh: int
    remembered: int


def side_results(plays: Sequence[Played], asking: Replay, scoring: RememberedScores) -> dict[str, Any]:
    """A side's results, as results.json keeps them, of `plays`, asked of Haiku through `asking` and scored by
    `scoring`, which is asked only now."""
    kept = kept_stretches(plays, scoring.scores)
    seconds = sum(play.stretch.end_s - play.stretch.start_s for play in plays)
    asks = sum(play.asks for play in plays)
    made_up = Tally()
    for play in plays:
        made_up.add(play.mistakes)
    return {
        **measured(kept),
        _ASKS: {
            "asks": asks,
            "fresh": asking.fresh,
            "remembered": asking.remembered,
            "failed": asking.failed,
            "unseen": sum(play.unseen for play in plays),
            "per_minute": round(60 * asks / seconds, 2) if seconds else None,
        },
        _SCORES: {"fresh": scoring.fresh, "remembered": scoring.remembered},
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
    """Where a kept stretch was played: its meeting, from and to, and its Moments' turns."""
    return stretch["meeting"], stretch["from_s"], stretch["to_s"], stretch["moments"]


def played_from(results: dict[str, Any]) -> tuple[int, int]:
    """How many meetings a side's stretches were played from, and how many Moments they hold."""
    stretches = stretches_of(results)
    return len({stretch["meeting"] for stretch in stretches}), sum(len(stretch["moments"]) for stretch in stretches)


def asked(results: dict[str, Any]) -> Asked:
    """How a side asked Haiku."""
    asks = results[_ASKS]
    return Asked(asks["fresh"], asks["remembered"], asks.get("failed"), results[_HAIKU]["dollars"])


def scored(results: dict[str, Any]) -> Scored:
    """How a side had its Clauses scored by meaning."""
    return Scored(results[_SCORES]["fresh"], results[_SCORES]["remembered"])


def kept_stretches(plays: Sequence[Played], scoring: Scoring) -> list[dict[str, Any]]:
    """Each of `plays` as its stretch is kept: where it was played from, and the raw values the Measures read, each
    Clause as first shown and as finally shown scored by `scoring`, asked once for all of them."""
    shown = [_shown(play) for play in plays]
    pairs = [(clause.said, clause.read) for first, final, _, _ in shown for clause in (*first, *final)]
    scores = iter(scoring(pairs))
    kept = []
    for play, (first, final, characters, taken_back) in zip(plays, shown, strict=True):
        stretch = play.stretch
        kept.append(
            {
                "meeting": stretch.meeting.name,
                "from_s": round(stretch.start_s, 2),
                "to_s": round(stretch.end_s, 2),
                "moments": list(stretch.moments),
                "first_shown": [
                    {
                        "said": clause.said,
                        "read": clause.read,
                        "lag_s": round(at - clause.said_by, 3),
                        "meaning_score": round(next(scores), 4),
                    }
                    for clause, at in first.items()
                ],
                "finally_shown": [
                    {"said": clause.said, "read": clause.read, "meaning_score": round(next(scores), 4)}
                    for clause in final
                ],
                "characters_shown": characters,
                "characters_taken_back": taken_back,
            }
        )
    return kept


def watched_stretches(
    plays: Sequence[Played], kept: Sequence[dict[str, Any]], spoken: str, reading: str
) -> tuple[WatchedStretch, ...]:
    """Each of `plays`, of `spoken` read in `reading`, as Watching shows it beside `kept`, as kept_stretches keeps it:
    each Clause first shown, in the order said, with its Lag and Meaning score, and what its reader was sent."""
    return tuple(
        WatchedStretch(
            # Its meeting and from, alike on both sides; a whole second said without its ".0".
            f"{stretch['meeting']} {repr(stretch['from_s']).removesuffix('.0')}",
            stretch["meeting"],
            stretch["from_s"],
            stretch["to_s"],
            tuple(stretch["moments"]),
            tuple(
                sorted(
                    (
                        WatchedClause(
                            spoken,
                            each["said"],
                            round(clause.said_by, 3),
                            (WatchedReading(reading, each["read"], at, each["lag_s"], each["meaning_score"]),),
                        )
                        for (clause, at), each in zip(_shown(play)[0].items(), stretch["first_shown"], strict=True)
                    ),
                    key=lambda clause: clause.said_s,
                )
            ),
            (WatchedReader(spoken, reading, play.received),),
        )
        for play, stretch in zip(plays, kept, strict=True)
    )


def measured(stretches: Sequence[dict[str, Any]]) -> dict[str, Figures]:
    """Each Measure, by its name, read from `stretches` as kept_stretches keeps them."""
    first = [clause for stretch in stretches for clause in stretch["first_shown"]]
    final = [clause for stretch in stretches for clause in stretch["finally_shown"]]
    shown = sum(stretch["characters_shown"] for stretch in stretches)
    taken_back = sum(stretch["characters_taken_back"] for stretch in stretches)
    return {
        LAG: typical_and_slowest([clause["lag_s"] for clause in first]),
        ERASURE: {"per_100_characters": round(100 * taken_back / shown, 2) if shown else None},
        MEANING_SCORE: {"first_shown": _mean(first), "finally_shown": _mean(final)},
    }


def _mean(clauses: Sequence[dict[str, Any]]) -> float | None:
    return round(float(np.mean([clause["meaning_score"] for clause in clauses])), 4) if clauses else None


def _shown(play: Played) -> tuple[dict[ShownClause, float], tuple[ShownClause, ...], int, int]:
    """Of one stretch's screens: each Clause first shown, with when, in seconds of the stretch; the Clauses as finally
    shown; and the visible characters of the Reading language shown and taken back."""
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
