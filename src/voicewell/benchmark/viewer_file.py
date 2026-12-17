"""The Viewer file: one per run, kept beside its results, and what the Viewer sends its page of a whole run. Both shapes
are defined here once, in one layout; the Viewer's types are generated from them, and the page only draws them."""

import dataclasses
import inspect
import json
import types
import typing
from dataclasses import dataclass
from typing import Any, Literal, TypeAliasType

from voicewell.benchmark.timed_turns import Turn
from voicewell.played_table import Received, TraceEntry

# The Viewer file's name in a run's folder.
VIEWER_FILE = "viewer.json"
# The layout written into every Viewer file, so a file in any other is refused rather than read wrongly.
LAYOUT = 15


@dataclass(frozen=True)
class RecordingClock:
    """Where the session's moments fall in a Phone's Recording, which starts at its tap, on its own clock: the
    session's moment `t`, in seconds, is its Recording's second
    `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap."""

    recording_at_session_start: float
    recording_seconds_per_session_second: float


@dataclass(frozen=True)
class ViewerPhone(RecordingClock):
    """A Phone of a Clip: where the session's moments fall in its Recording, as its Recording clock says; its
    name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds on
    the session's clock."""

    name: str
    recording_file: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class ShownFigure:
    """One figure of a Metric as the Viewer shows it: its name, such as median; its value with its unit, or none; and
    whether it is beyond its Metric's limit."""

    name: str
    value: str
    beyond: bool


@dataclass(frozen=True)
class ScoredMetric:
    """One Metric of a row: what it means, said plainly; its figures; and the limit beside them as said, or None for
    none."""

    name: str
    meaning: str
    figures: tuple[ShownFigure, ...]
    limit: str | None


@dataclass(frozen=True)
class ScoredRow:
    """One row of a Clip's scores: its name, its Reference turns, the
    words said in them and how many came out wrong; its headline, the Metrics the Viewer shows first, each by its first
    figure; and every Metric, the headline's first. Every row holds the same Metrics in one order."""

    row: str
    turns: int
    words_said: int
    wrong_words: int
    headline: tuple[ScoredMetric, ...]
    metrics: tuple[ScoredMetric, ...]


@dataclass(frozen=True)
class WrongWord:
    """A word said that a Clip's reader was shown wrong, as scoring found it: a deletion, a substitution by another, or
    shown right under another Speaker's Voice, a speaker confusion; its Reference turn, counted from 0; the word as
    said, cleaned up as scored, and when, on the first Phone's clock; and what was shown in its place and under which
    voice, nothing and None for a deletion."""

    kind: Literal["deletion", "substitution", "speaker confusion"]
    turn: int
    said: str
    start_s: float
    end_s: float
    shown: str
    voice: str | None


@dataclass(frozen=True)
class ShownLine:
    """A Saved line a Clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
    heard, its first word's start to its last word's end, on the first Phone's clock; its Latency, the median wait from
    saying one of its words shown right to that word first showing, or None for none shown right; and whether that is
    past the limit Latency is held to."""

    voice: str
    words: str
    start_s: float
    end_s: float
    latency_s: float | None
    slow: bool


@dataclass(frozen=True)
class SpeakerVoices:
    """An Reference speaker of a Clip, as scoring matched them with words free to be any voice's: each
    Voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
    were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown."""

    speaker: str
    voices: tuple[str, ...]
    words_shown: int


@dataclass(frozen=True)
class ViewerClause:
    """A Clause the reader was shown in its Target language: the Final words it translates; its translation as it
    first showed and as it showed last; when its words were said, from the first's start to the last's end, on the
    first Phone's clock; when its translation first reached the reader, on the session's clock; its Latency, in
    seconds; and the Quality estimate of each form, first and final, None where not estimated."""

    said: str
    first: str
    final: str
    from_s: float
    to_s: float
    shown_at: float
    latency_s: float
    first_estimate: float | None
    final_estimate: float | None


@dataclass(frozen=True)
class ViewerClip:
    """A Clip as the Viewer shows it: its Condition, name and Phones, the first first; its Reference, on the first Phone's
    clock; its scores, row by row; every word shown wrong, line shown and Speaker's Voices, in order; its Trace and every
    message the reader Phone, reading in the Target language, received, on the session's clock; and each Clause the
    reader was shown, first shown first."""

    condition: str
    name: str
    phones: tuple[ViewerPhone, ...]
    reference: tuple[Turn, ...]
    scores: tuple[ScoredRow, ...]
    wrong_words: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    trace: tuple[TraceEntry, ...]
    reader: tuple[Received, ...]
    clauses: tuple[ViewerClause, ...]


@dataclass(frozen=True)
class ViewerFile:
    """A run's Viewer file: the run's name, and when it started, as an ISO time."""

    plan: str
    started: str


@dataclass(frozen=True)
class ViewerDiarizationFile(ViewerFile):
    """A run of the 2×2's Viewer file, with each Clip it played, in order."""

    clips: tuple[ViewerClip, ...]


@dataclass(frozen=True)
class WholeRunMark:
    """How one figure of a whole run moved since the earlier run, as their comparison judges it: the Source language's
    code, and the Target language's for a figure of translation, else None; its row, None for none; its name, such as
    "Latency, median"; its value in the earlier run, None with no earlier run, and in this one, with its unit, or none;
    better, worse or about the same; and its limit as said, or None."""

    source: str
    target: str | None
    row: str | None
    name: str
    earlier_run: str | None
    this_run: str
    moved: Literal["better", "worse", "about the same"]
    limit: str | None


# Each kind of Error, by its name in the Errors list.
type ErrorKind = Literal[
    "Deletions",
    "Substitutions",
    "Speaker confusion",
    "Voice split",
    "Haiku explained instead of translating",
    "Left untranslated",
    "Slow to appear",
]
# An Error of this run alone, of both it and the earlier run, or of the earlier run alone; or of a run with no earlier run
# to mark it against.
type ErrorStatus = Literal["new", "still there", "fixed", "found"]


@dataclass(frozen=True)
class ErrorFound:
    """One thing a run got wrong that a reader would notice: its kind; its status; the Source language, and the Target
    language for an Error of translation, else None; its Clip and when, on its first Phone's clock, one of translation
    until its translation reached the reader; what was said, by whom; and what the earlier run and this one showed
    there, None for a run that played no such turn or Clause, or no earlier run."""

    kind: ErrorKind
    status: ErrorStatus
    source: str
    target: str | None
    place: str
    from_s: float
    to_s: float
    said: str
    earlier_run: str | None
    this_run: str | None


@dataclass(frozen=True)
class ViewerLanguage:
    """A language of a run: its code, and its name in English, as the Viewer labels it."""

    code: str
    name: str


# How a Condition moved, as its square in the first view's grid says: by its three headline Metrics, worse if any got
# worse, else better if any got better.
type SquareMoved = Literal["worse", "better", "about the same"]


@dataclass(frozen=True)
class FirstSquare:
    """One Condition's square in the first view's grid, or the run's when it kept no Condition: its name, such as "2
    speakers heard by 2 phones"; how it moved; how many of its Errors are new; and the first Clip it played, by its
    picker value."""

    name: str
    moved: SquareMoved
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
    """What the Viewer shows of a run: the run folder's name; the line naming the earlier run it is compared with, or
    saying there is none; every language the run said or read, its Translation direction's Source language first; the codes of those it
    said; how each figure of each Condition moved; the run's Errors, in the order they happened; what it shows first;
    and each Condition's worst-estimated Clauses, in the order played."""

    run: str
    compared_with: str
    languages: tuple[ViewerLanguage, ...]
    source_languages: tuple[str, ...]
    whole_run: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    first_view: FirstView
    worst_estimated: tuple[WorstEstimated, ...]


@dataclass(frozen=True)
class ViewerDiarizationRun(ViewerRun):
    """A run of the 2×2 as the Viewer shows it, with the Viewer file of the earlier run it is compared with, None for
    none, and its own."""

    benchmark: Literal["diarization"]
    earlier_run: ViewerDiarizationFile | None
    this_run: ViewerDiarizationFile


# What the Viewer shows of a run.
type SentToViewer = ViewerDiarizationRun


def written(viewed: ViewerDiarizationFile | SentToViewer) -> str:
    """`viewed` as its file holds it, or as the Viewer sends it, in today's layout, which `read_viewer_file` reads back;
    every message as it was sent."""
    return json.dumps({"layout": LAYOUT, **dataclasses.asdict(viewed)})


def read_viewer_file[T: (ViewerDiarizationFile, ViewerDiarizationRun)](kept: str, as_: type[T]) -> T:
    """A Viewer file, or what the Viewer sends, as `written` wrote it; fails with ValueError for any text `written`
    didn't write as `as_` in its layout, such as a file in another layout."""
    try:
        read = json.loads(kept)
        if read["layout"] != LAYOUT:
            raise ValueError(f"a Viewer file in layout {read['layout']}, not {LAYOUT}")
        viewed: T = _read(as_, read)
    except (KeyError, TypeError) as wrong:
        raise ValueError(f"not a Viewer file in layout {LAYOUT}: {wrong!r}") from wrong
    return viewed


def _of_the_phone_link(hint: TypeAliasType) -> bool:
    # A Phone's messages are the Phone link's, read and typed by its own definitions.
    return str(hint.__module__).startswith("voicewell.phone_link")


def _read(hint: Any, kept: Any) -> Any:
    """`kept`, JSON as read, as the `hint` it was written as, failing on anything else."""
    if isinstance(hint, TypeAliasType):
        if _of_the_phone_link(hint):
            return Received.read_message(kept)
        return _read(hint.__value__, kept)
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        hints = typing.get_type_hints(hint)
        return hint(**{field.name: _read(hints[field.name], kept[field.name]) for field in dataclasses.fields(hint)})
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is tuple:
        return tuple(_read(args[0], each) for each in kept)
    if origin in (typing.Union, types.UnionType):
        (other,) = [arg for arg in args if arg is not types.NoneType]
        return None if kept is None else _read(other, kept)
    if origin is Literal and kept in args:
        return kept
    if hint is float and isinstance(kept, int | float):
        return float(kept)
    if hint in (int, str, bool) and type(kept) is hint:
        return kept
    raise ValueError(f"{kept!r} is no {hint}")


# The Phone page's one doorway for another page that shows it, from the Viewer.
_PHONE_PAGE_SHOWN_ELSEWHERE = "../../../../../phone_page/src/shown_elsewhere"


def typescript() -> str:
    """What the Viewer is sent, as TypeScript, `SentToViewer` last, a Phone's messages the Phone link's own ToPhone. The same
    definitions always give the same text."""
    defined: dict[str, str] = {}

    def named(hint: Any) -> str:
        if isinstance(hint, TypeAliasType):
            if _of_the_phone_link(hint):
                return hint.__name__
            if hint.__name__ not in defined:
                defined[hint.__name__] = f"export type {hint.__name__} = {named(hint.__value__)};\n"
            return hint.__name__
        if isinstance(hint, type) and dataclasses.is_dataclass(hint):
            name = hint.__name__
            if name not in defined:
                hints = typing.get_type_hints(hint)
                bases = [base for base in hint.__bases__ if dataclasses.is_dataclass(base)]
                extends = "".join(f" extends {named(base)}" for base in bases)
                inherited = {field.name for base in bases for field in dataclasses.fields(base)}
                fields = "".join(
                    f"  readonly {field.name}: {named(hints[field.name])};\n"
                    for field in dataclasses.fields(hint)
                    if field.name not in inherited
                )
                defined[name] = f"{_doc_comment(hint)}export interface {name}{extends} {{\n{fields}}}\n"
            return name
        origin, args = typing.get_origin(hint), typing.get_args(hint)
        if origin is tuple:
            each = named(args[0])
            return f"readonly ({each})[]" if " " in each else f"readonly {each}[]"
        if origin in (typing.Union, types.UnionType):
            return " | ".join(named(arg) for arg in args)
        if origin is Literal:
            return " | ".join(json.dumps(arg) for arg in args)
        simple = {float: "number", int: "number", str: "string", bool: "boolean", types.NoneType: "null"}
        return simple[hint]

    named(SentToViewer)
    return f'import type {{ ToPhone }} from "{_PHONE_PAGE_SHOWN_ELSEWHERE}";\n\n' + "\n".join(defined.values())


def _doc_comment(definition: type) -> str:
    lines = inspect.cleandoc(definition.__doc__ or "").splitlines()
    return "/**\n" + "".join(f" * {line}\n" if line else " *\n" for line in lines) + " */\n"
