"""A run's first view, at the top of the Viewer: a one-line verdict, a grid with a square for each Condition, a card only
for each that moved, and one line for those that held steady, each judged by its part's headline Metrics, moved as its
Whole run marks say; and beside it each Condition's worst-estimated Clauses, where a diagnosis of translation starts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from voicewell.benchmark.parts.metric import Moved, WholeRunMark
from voicewell.benchmark.parts.part import Metrics
from voicewell.benchmark.viewer.errors import ErrorFound
from voicewell.benchmark.viewer.kept import ViewerFile

# How many of a Condition's worst-estimated Clauses are listed. Guessed, as a screenful.
_WORST_LISTED = 10


@dataclass(frozen=True)
class FirstSquare:
    """One Condition's square in the first view's grid: its name, such as "2 speakers heard by 2 phones"; how it moved, worse
    if any of its headline Metrics got worse, else better if any got better; how many of its Errors are new; and the first
    Clip it played, by its picker value."""

    name: str
    moved: Moved
    new_errors: int
    place: str


@dataclass(frozen=True)
class FirstCard:
    """A Condition that moved, as the first view's card shows it: its name, as its square has it; whether it got worse
    or better; how many of its Errors are new; and only its headline figures that moved."""

    name: str
    moved: Literal["worse", "better"]
    new_errors: int
    marks: tuple[WholeRunMark, ...]


@dataclass(frozen=True)
class FirstView:
    """What a run shows first in the Viewer: its one-line verdict; its grid, a square for each Condition; a card for
    each Condition that moved, worse first; and the names of the Conditions about the same."""

    verdict: str
    squares: tuple[FirstSquare, ...]
    cards: tuple[FirstCard, ...]
    steady: tuple[str, ...]


@dataclass(frozen=True)
class EstimatedClause:
    """A Clause as the worst-estimated list shows it: its Clip, by picker value; when its translation first reached the
    reader, on the session's clock, where it opens; its Final words; the form shown that was estimated worse, first or
    final; and that form's Quality estimate, lower being better."""

    place: str
    at: float
    said: str
    shown: str
    estimate: float


@dataclass(frozen=True)
class WorstEstimated:
    """A Condition's worst-estimated Clauses, as the run showed them: its name, and its Clauses, worst first."""

    condition: str
    clauses: tuple[EstimatedClause, ...]


def marks(metrics: Metrics, last: Mapping[str, Any] | None, now: Mapping[str, Any]) -> tuple[WholeRunMark, ...]:
    """How each figure `metrics` are judged by moved in the results `now` since the `last` run's, None for none, by Condition."""
    was = None if last is None else {condition["condition"]: condition for condition in last["conditions"]}
    return tuple(
        mark
        for condition in now["conditions"]
        for metric in metrics.every
        for mark in metric.marks(None if was is None else was.get(condition["condition"], {}), condition)
    )


def first_view(
    run: ViewerFile, metrics: Metrics, marks: Sequence[WholeRunMark], errors: Sequence[ErrorFound], compared: bool
) -> FirstView:
    """What `run`, read by `metrics`, shows first, each of its figures moved as `marks` say, with its `errors`; `compared`
    says whether it is with a last run."""
    headline = {metric.headline for metric in metrics.every}
    squares: list[FirstSquare] = []
    cards: list[FirstCard] = []
    for name in dict.fromkeys(clip.condition for clip in run.clips):
        places = [clip.name for clip in run.clips if clip.condition == name]
        new = sum(error.status == "new" for error in errors if error.place in places)
        differing = tuple(
            mark
            for mark in marks
            if mark.condition == name and mark.name in headline and mark.moved != "about the same"
        )
        moved: Moved = "about the same"
        if differing:
            moved = "worse" if any(mark.moved == "worse" for mark in differing) else "better"
        squares.append(FirstSquare(name, moved, new, places[0]))
        if moved != "about the same":
            cards.append(FirstCard(name, moved, new, differing))
    worse = sum(square.moved == "worse" for square in squares)
    total = len(squares)
    verdict = f"Worse in {worse} of {total} Condition{'s' * (total != 1)}" if worse else "Nothing got worse"
    return FirstView(
        verdict if compared else "No last run to compare with",
        tuple(squares),
        tuple(sorted(cards, key=lambda card: card.moved != "worse")),
        tuple(square.name for square in squares if square.moved == "about the same"),
    )


def worst_estimated(run: ViewerFile) -> tuple[WorstEstimated, ...]:
    """Each Condition `run` played, in the order played, with its worst-estimated Clauses, worst first, each by the
    worse estimated of its forms shown, first or final; a Clause not estimated is left out."""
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
