"""A run's first view, at the top of the Viewer: a one-line verdict, a grid with a square for each Condition, a card only
for each that moved, and one line for those that held steady, each judged by three headline Metrics, moved as its
Whole run marks say; and beside it each Condition's worst-estimated Clauses, where a diagnosis of translation starts."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from voicewell import languages
from voicewell.benchmark.viewer_file import (
    ErrorFound,
    EstimatedClause,
    FirstCard,
    FirstSquare,
    FirstView,
    SquareMoved,
    ViewerDiarizationFile,
    WholeRunMark,
    WorstEstimated,
)

# The headline figures, by their Whole run marks' names: each Condition's median Coverage, Purity and Voices.
_HEADLINE = frozenset({"Coverage, median", "Purity, median", "Speaker count error, median voices"})


# How many of a Condition's worst-estimated Clauses are listed. Guessed, as a screenful.
_WORST_LISTED = 10


@dataclass(frozen=True)
class Played:
    """A run as played: the language said, by its code; how each of its figures moved; its Errors; the first Clip it
    played, by its picker value; the Condition each Clip played in, by its picker value, so each Condition is a square
    of its own; and whether it is compared with an earlier run."""

    source: str
    marks: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    place: str
    conditions: Mapping[str, str]
    compared: bool


def first_view(played: Played) -> FirstView:
    """What the run `played` shows first."""
    squares: list[FirstSquare] = []
    cards: list[FirstCard] = []
    for name, marks, errors, place in _squared(played):
        new = sum(error.status == "new" for error in errors)
        moved = [mark for mark in marks if mark.name in _HEADLINE and mark.moved != "about the same"]
        # No figure is held to a limit, each judged by the way its Metric points.
        said: SquareMoved = "about the same"
        if any(mark.moved == "worse" for mark in moved):
            said = "worse"
        elif moved:
            said = "better"
        squares.append(FirstSquare(name, said, new, place))
        if said in ("worse", "better"):
            cards.append(FirstCard(name, "worse" if said == "worse" else "better", new, tuple(moved)))
    worse = sum(square.moved == "worse" for square in squares)
    total = len(squares)
    verdict = f"Worse in {worse} of {total} Condition{'s' * (total != 1)}" if worse else "Nothing got worse"
    return FirstView(
        verdict if played.compared else "No earlier run to compare with",
        tuple(squares),
        tuple(sorted(cards, key=lambda card: card.moved != "worse")),
        tuple(square.name for square in squares if square.moved == "about the same"),
    )


def _squared(played: Played) -> Iterator[tuple[str, tuple[WholeRunMark, ...], tuple[ErrorFound, ...], str]]:
    """Each square of `played`, with its name, marks, Errors and first Clip: one for each Condition, or one for the run,
    named by its language, when it kept none."""
    rows = dict.fromkeys(mark.row for mark in played.marks if mark.row is not None)
    if not rows:
        yield languages.english_name(played.source), played.marks, played.errors, played.place
        return
    for row in rows:
        places = [place for place, condition in played.conditions.items() if condition == row]
        yield (
            row,
            tuple(mark for mark in played.marks if mark.row == row),
            tuple(error for error in played.errors if error.place in places),
            places[0],
        )


def worst_estimated(run: ViewerDiarizationFile) -> tuple[WorstEstimated, ...]:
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
