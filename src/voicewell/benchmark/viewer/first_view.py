"""A run's first view, at the top of the Viewer: a one-line verdict, a grid with a square for each Condition, a card only
for each that moved, and one line for those that held steady, each judged by its part's headline Metrics, moved as its
Whole run marks say; and beside it each Condition's worst-estimated Clauses, where a diagnosis of translation starts."""

from collections.abc import Sequence

from voicewell.benchmark.parts import Metrics
from voicewell.benchmark.parts.metric import Moved, WholeRunMark
from voicewell.benchmark.viewer.sent import (
    ErrorFound,
    EstimatedClause,
    FirstCard,
    FirstSquare,
    FirstView,
    WorstEstimated,
)
from voicewell.benchmark.viewer_file import ViewerFile

# How many of a Condition's worst-estimated Clauses are listed. Guessed, as a screenful.
_WORST_LISTED = 10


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
