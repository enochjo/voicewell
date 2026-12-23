"""What the Viewer sends its page of a whole run, which only draws it; the page's types are generated from these."""

from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.parts import BenchmarkPart, ClauseErrorKind
from voicewell.benchmark.parts.metric import Moved, WholeRunMark
from voicewell.benchmark.viewer_file import ViewerFile

# Each kind of Error of who spoke when, by its name in the Errors list, in the order Errors at one moment are listed.
type DiarizationErrorKind = Literal["Deletions", "Substitutions", "Speaker confusion", "Voice split"]
# An Error of this run alone, of both it and the last run, or of the last run alone; or of a run with no last run
# to mark it against.
type ErrorStatus = Literal["new", "still there", "fixed", "found"]


@dataclass(frozen=True)
class ErrorFound:
    """One thing a run got wrong that a reader would notice: its kind; its status; the Target language for an Error of
    translation, else None; its Clip and when, on its first Phone's clock, one of translation
    until its translation reached the reader; what was said, by whom; and what the last run and this one showed
    there, None for a run that played no such turn or Clause, or no last run."""

    kind: DiarizationErrorKind | ClauseErrorKind
    status: ErrorStatus
    target: str | None
    place: str
    from_s: float
    to_s: float
    said: str
    last_run: str | None
    this_run: str | None


@dataclass(frozen=True)
class ViewerLanguage:
    """A language of a run: its code, and its name in English, as the Viewer labels it."""

    code: str
    name: str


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


@dataclass(frozen=True)
class ViewerRun:
    """What the Viewer shows of a run: its folder's name and its part; the lines naming the last run, or saying there is
    none, and its Config; its Source language, then any Target language; how each figure moved; its Errors, in order; what
    it shows first; its worst-estimated Clauses; and the last run's Viewer file, None for none, and its own."""

    run: str
    benchmark: BenchmarkPart
    compared_with: str
    config: str
    languages: tuple[ViewerLanguage, ...]
    whole_run: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    first_view: FirstView
    worst_estimated: tuple[WorstEstimated, ...]
    last_run: ViewerFile | None
    this_run: ViewerFile
