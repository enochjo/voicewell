from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.parts.metric import KeptCondition, Moved, WholeRunMark
from voicewell.benchmark.parts.part import Metrics
from voicewell.benchmark.viewer.errors import ErrorFound
from voicewell.benchmark.viewer.kept import ViewerFile

_WORST_LISTED = 10


@dataclass(frozen=True)
class FirstSquare:
    name: str
    moved: Moved
    new_errors: int
    place: str


@dataclass(frozen=True)
class FirstCard:
    name: str
    moved: Literal["worse", "better"]
    new_errors: int
    marks: tuple[WholeRunMark, ...]


@dataclass(frozen=True)
class FirstView:
    verdict: str
    squares: tuple[FirstSquare, ...]
    cards: tuple[FirstCard, ...]
    steady: tuple[str, ...]


@dataclass(frozen=True)
class EstimatedClause:
    place: str
    at: float
    said: str
    shown: str
    estimate: float


@dataclass(frozen=True)
class WorstEstimated:
    condition: str
    clauses: tuple[EstimatedClause, ...]


def marks(
    metrics: Metrics, last: Sequence[KeptCondition] | None, now: Sequence[KeptCondition]
) -> tuple[WholeRunMark, ...]:
    was = None if last is None else {condition.name: condition.scores for condition in last}
    return tuple(
        mark
        for condition in now
        for metric in metrics.every
        for mark in metric.marks(None if was is None else was.get(condition.name, {}), condition)
    )


def first_view(
    run: ViewerFile, metrics: Metrics, marks: Sequence[WholeRunMark], errors: Sequence[ErrorFound], compared: bool
) -> FirstView:
    headline = {metric.headline for metric in metrics.every}
    squares: list[FirstSquare] = []
    cards: list[FirstCard] = []
    for name in dict.fromkeys(clip.condition for clip in run.clips):
        places = [clip.name for clip in run.clips if clip.condition == name]
        new_errors = sum(error.status == "new" for error in errors if error.place in places)
        differing = tuple(
            mark
            for mark in marks
            if mark.condition == name and mark.name in headline and mark.moved != "about the same"
        )
        moved: Moved = "about the same"
        if differing:
            moved = "worse" if any(mark.moved == "worse" for mark in differing) else "better"
        squares.append(FirstSquare(name, moved, new_errors, places[0]))
        if moved != "about the same":
            cards.append(FirstCard(name, moved, new_errors, differing))
    worse = sum(square.moved == "worse" for square in squares)
    total = len(squares)
    steady = tuple(square.name for square in squares if square.moved == "about the same")
    verdict = f"Worse in {worse} of {total} Condition{'s' * (total != 1)}" if worse else "Nothing got worse"
    return FirstView(
        verdict if compared else "No last run to compare with",
        tuple(squares),
        tuple(sorted(cards, key=lambda card: card.moved != "worse")),
        steady,
    )


def worst_estimated(run: ViewerFile) -> tuple[WorstEstimated, ...]:
    by_condition: dict[str, list[EstimatedClause]] = {}
    for clip in run.clips:
        listed = by_condition.setdefault(clip.condition, [])
        for clause in clip.clauses:
            forms = [
                (estimate, shown)
                for estimate, shown in ((clause.first_estimate, clause.first), (clause.final_estimate, clause.final))
                if estimate is not None
            ]
            if forms:
                estimate, shown = max(forms, key=lambda form: form[0])
                listed.append(EstimatedClause(clip.name, clause.shown_at, clause.said, shown, estimate))
    return tuple(
        WorstEstimated(condition, tuple(sorted(clauses, key=lambda clause: -clause.estimate)[:_WORST_LISTED]))
        for condition, clauses in by_condition.items()
    )
