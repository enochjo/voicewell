"""The Translation route's Measures. Most are read from one row of a reading, its judged turns; a few from the whole
side, all it played and asked."""

from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.bench.measure import Figures, Measure, typical_and_slowest
from voicewell.bench.translation.judging import ClauseJudged, TurnJudged

# What the rest of the route reads; the plan check reads OFFERED.
__all__ = ["OFFERED", "RowMeasure", "SideMeasure", "WholeSide"]

# A row's judged turns.
type Row = Sequence[TurnJudged]


@dataclass(frozen=True)
class WholeSide:
    """All one side played and asked: seconds of talk played, Translation asks and those unseen, and the Judge's asks
    and subscription dollars."""

    seconds: float
    asks: int
    unseen: int
    judge_asks: int
    judge_dollars: float


class RowMeasure(Measure[Row]):
    """Read from one row of a reading."""


class SideMeasure(Measure[WholeSide]):
    """Read from the whole side."""


def _every_clause(row: Row) -> list[ClauseJudged]:
    return [clause for turn in row for clause in turn.clauses]


def _per_100_clauses(row: Row, count: int) -> float | None:
    """`count` per 100 of the row's Judged clauses; none in none is no figure."""
    clauses = len(_every_clause(row))
    return round(100 * count / clauses, 2) if clauses else None


def _judge(side: WholeSide) -> Figures:
    """Judge: what judging the side used of the owner's subscription, in the dollars reported for it, and its asks."""
    return {"subscription_dollars": round(side.judge_dollars, 2), "asks": side.judge_asks}


def _lost_wrong_and_invented(row: Row) -> Figures:
    """Lost, wrong and invented: of the final Korean, the row's Judged clauses per 100 it never says or says wrongly,
    and the things it tells that nobody said, per 100 Judged clauses; each beside the best case's."""
    clauses = _every_clause(row)
    return {
        "lost_per_100_clauses": _per_100_clauses(row, sum(clause.ending == "lost" for clause in clauses)),
        "wrong_per_100_clauses": _per_100_clauses(row, sum(clause.ending == "wrong" for clause in clauses)),
        "invented_per_100_clauses": _per_100_clauses(row, sum(turn.invented for turn in row)),
        "best_case_lost_per_100_clauses": _per_100_clauses(row, sum(clause.best_case == "lost" for clause in clauses)),
        "best_case_wrong_per_100_clauses": _per_100_clauses(
            row, sum(clause.best_case == "wrong" for clause in clauses)
        ),
        "best_case_invented_per_100_clauses": _per_100_clauses(row, sum(turn.best_case_invented for turn in row)),
    }


def _misleading_shown(row: Row) -> Figures:
    """Misleading shown: the row's Judged clauses per 100 that at some point misled the reader, and of them those later
    put right."""
    clauses = _every_clause(row)
    return {
        "per_100_clauses": _per_100_clauses(row, sum(clause.misled for clause in clauses)),
        "put_right_per_100_clauses": _per_100_clauses(row, sum(clause.misled_for is not None for clause in clauses)),
    }


def _misled_for(row: Row) -> Figures:
    """Misled for: how long the reader was misled about each of the row's Judged clauses later put right, typical and
    slowest."""
    return typical_and_slowest([c.misled_for for c in _every_clause(row) if c.misled_for is not None])


def _rewordings(row: Row) -> Figures:
    """Rewordings: changes taking away Korean a reader saw that moved no answer of the row's Judged clauses, each
    counted once, and only when every one of them it touched was understood before it, per 100 Judged clauses."""
    seen: dict[tuple[str, float, int], set[str]] = {}
    for clause in _every_clause(row):
        for change, status in clause.changes.items():
            seen.setdefault(change, set()).add(status)
    return {
        "per_100_clauses": _per_100_clauses(row, sum(statuses == {"after understood"} for statuses in seen.values()))
    }


def _translation_asks(side: WholeSide) -> Figures:
    """Translation asks: how many a minute of talk played, and the share answered but never shown."""
    return {
        "per_minute": round(60 * side.asks / side.seconds, 2) if side.seconds else None,
        "unseen_share": round(side.unseen / side.asks, 4) if side.asks else None,
    }


def _understood_at(row: Row) -> Figures:
    """Understood at: how long after each of the row's Judged clauses was said the reader understood it for good,
    typical and the slowest one in ten, held to twice the typical's limit."""
    return typical_and_slowest([c.understood_after for c in _every_clause(row) if c.understood_after is not None])


_MEASURES: tuple[RowMeasure | SideMeasure, ...] = (
    SideMeasure("Judge", _judge),
    RowMeasure("Lost, wrong and invented", _lost_wrong_and_invented),
    RowMeasure("Misleading shown", _misleading_shown, 5.0, lambda limit: f"under {limit:g} in 100"),
    RowMeasure("Misled for", _misled_for),
    RowMeasure("Rewordings", _rewordings),
    SideMeasure("Translation asks", _translation_asks),
    RowMeasure(
        "Understood at",
        _understood_at,
        3.0,
        lambda limit: f"{limit:g} s or less typical, {2 * limit:g} s or less slowest",
    ),
)

# Every Measure, by its name.
OFFERED = {measure.name: measure for measure in _MEASURES}
