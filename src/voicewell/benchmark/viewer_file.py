"""The Viewer file: one per played side of a reading, kept beside its results, and what the Viewer sends
its page of a whole run. Both shapes are defined here once, in one layout; the Viewer's types are generated from
them, and the page only draws them."""

import dataclasses
import inspect
import json
import types
import typing
from dataclasses import dataclass
from typing import Any, Literal, TypeAliasType

from voicewell.benchmark.timed_turns import Turn
from voicewell.played_table import Received, TraceEntry

# The Viewer file's name in a side's folder.
VIEWER_FILE = "viewer.json"
# The layout written into every Viewer file, so a file in any other is refused rather than read wrongly.
LAYOUT = 14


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
    figure; and every Metric the plan shows, the headline's first. Every row holds the same Metrics in one order."""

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
class ViewerClip:
    """A Clip as the Viewer shows it: its Condition and name; each of its Phones, the first Phone first; its
    Reference, on the first Phone's clock; its scores over its own turns, row by row; every word it was shown wrong, in the
    order said; each line it was shown, in the order heard; who is who, each speaker in the order first said; and its
    Trace, each moment on the session's clock, in the order said."""

    condition: str
    name: str
    phones: tuple[ViewerPhone, ...]
    reference: tuple[Turn, ...]
    scores: tuple[ScoredRow, ...]
    wrong_words: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    trace: tuple[TraceEntry, ...]


@dataclass(frozen=True)
class ViewerReading:
    """What one reader of a Clause was shown as it first showed: the Reading language, by its code; the text; when it
    first showed, in seconds of its stretch; and its Latency and Quality estimate, as its side's results keep them,
    rounded."""

    language: str
    text: str
    shown_s: float
    latency_s: float
    quality_estimate: float


@dataclass(frozen=True)
class ViewerClause:
    """One Clause of a Translation stretch: the language it was said in, by its code; the words heard that it came
    from, as said; when the last of them was said, in seconds of its stretch; and what each reader of another language
    was shown for it, one reading per Reading language, in the run's order."""

    spoken: str
    said: str
    said_s: float
    readings: tuple[ViewerReading, ...]


@dataclass(frozen=True)
class ViewerReader:
    """A reader's Phone in a Translation stretch: the Language pair it read, by its codes, and every message it was
    sent, with when, in seconds of the stretch."""

    spoken: str
    reading: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class ViewerStretch:
    """A Translation stretch as the Viewer shows it: its place, by the picker's value for it, and as its side's results
    key it, its meeting, from and to, in seconds of the meeting, and the utterances picked in it; each Clause, in the order said;
    and each reader's Phone, one for each Language pair played over it."""

    place: str
    meeting: str
    from_s: float
    to_s: float
    utterances: tuple[int, ...]
    clauses: tuple[ViewerClause, ...]
    readers: tuple[ViewerReader, ...]


@dataclass(frozen=True)
class ViewerSide:
    """A played side as the Viewer shows it: the plan it read, or with none its run's name, and when the side started,
    as an ISO time."""

    plan: str
    started: str


@dataclass(frozen=True)
class ViewerDiarizationSide(ViewerSide):
    """A played Diarization side as the Viewer shows it, with each Clip it played, in order."""

    clips: tuple[ViewerClip, ...]


@dataclass(frozen=True)
class ViewerTranslationSide(ViewerSide):
    """A played Translation side as the Viewer shows it, with each stretch it played, in order."""

    stretches: tuple[ViewerStretch, ...]


# A side's Viewer file, of the benchmark it played.
type ViewerFile = ViewerDiarizationSide | ViewerTranslationSide


@dataclass(frozen=True)
class WholeRunMark:
    """How one figure of a whole run moved, as its sides' comparison judges it: their spoken and Reading
    languages' codes, the latter None on Diarization; its row, None on a benchmark with none; its name, such as "Latency,
    median"; its value on each side with its unit, or none; better, worse or about the same; and its limit as said, or
    None."""

    spoken: str
    reading: str | None
    row: str | None
    name: str
    before: str
    after: str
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
    "Quality estimate over limit",
    "Slow to appear",
]
# An Error on the after side alone, on both sides, or on the before side alone.
type ErrorStatus = Literal["new", "still there", "fixed"]


@dataclass(frozen=True)
class ErrorFound:
    """One thing a run got wrong that a reader would notice: its kind; new, still there or fixed; its sides' spoken
    and Reading languages' codes, the latter None on Diarization; its Clip or stretch, by picker value, and when on its
    clock; what was really said, by whom on Diarization; and what each side showed in its place, an Error or not, nothing
    for none, None for a side that played no such turn or said no such Clause."""

    kind: ErrorKind
    status: ErrorStatus
    spoken: str
    reading: str | None
    place: str
    from_s: float
    to_s: float
    said: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class ViewerLanguage:
    """A language of a run: its code, and its name in English, as the Viewer labels it."""

    code: str
    name: str


# How a reading moved, as its square in the first view's grid says: by its three headline Metrics, worse if any got
# worse, else better if any got better; a Language pair with no Quality estimate limit yet that held steady, no limit yet.
type SquareMoved = Literal["worse", "better", "about the same", "no limit yet", "not played"]


@dataclass(frozen=True)
class FirstSquare:
    """One Language pair's or Condition's square in the first view's grid: its spoken and Reading languages' codes, the latter None on
    Diarization; its name, such as "English read in Korean"; how it moved; how many of its Errors are new; and the first
    Clip or stretch it played, by its picker value, None for a reading not played."""

    spoken: str
    reading: str | None
    name: str
    moved: SquareMoved
    new_errors: int
    place: str | None


@dataclass(frozen=True)
class FirstCard:
    """A reading that moved, as the first view's card shows it: its languages and name, as its square has them;
    whether it got worse or better; how many of its Errors are new; and only its headline figures that moved."""

    spoken: str
    reading: str | None
    name: str
    moved: Literal["worse", "better"]
    new_errors: int
    marks: tuple[WholeRunMark, ...]


@dataclass(frozen=True)
class FirstView:
    """What a run shows first, in the Viewer and at the end of scripts/bench: its one-line verdict; its grid, the codes
    of the languages said in down the side and those read in along the top, none on Diarization, whose squares are one per
    table, and a square for each reading; a card for each reading that moved, worse first; the names of the readings
    about the same; and plain notes on what wasn't played or has no limit yet."""

    verdict: str
    said_in: tuple[str, ...]
    read_in: tuple[str, ...]
    squares: tuple[FirstSquare, ...]
    cards: tuple[FirstCard, ...]
    steady: tuple[str, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class ViewerRun:
    """What the Viewer shows of a run, whichever benchmark it read: the run folder's name; the run a reused before side was
    first played in, or None; every language the run said or read, spoken ones first, in its plan's order; the codes of
    those it said; how each figure of each Language pair or Condition moved; the run's Errors, each one's in the order they happened,
    its Language pairs in its plan's order; and what it shows first."""

    run: str
    kept_from: str | None
    languages: tuple[ViewerLanguage, ...]
    spoken: tuple[str, ...]
    whole_run: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    first_view: FirstView


@dataclass(frozen=True)
class ViewerDiarizationRun(ViewerRun):
    """A Diarization run as the Viewer shows it, with the Viewer file of each side, played by the code before the change
    and after it."""

    benchmark: Literal["diarization"]
    before: ViewerDiarizationSide
    after: ViewerDiarizationSide


@dataclass(frozen=True)
class ViewerLanguagePair:
    """A Language pair a Translation run read, by its codes, and the Quality estimate past which its Clauses strayed, None
    while it has no limit yet."""

    spoken: str
    reading: str
    quality_estimate_limit: float | None


@dataclass(frozen=True)
class ViewerTranslationRun(ViewerRun):
    """A Translation run as the Viewer shows it, with every Language pair's Viewer files joined into one of each side, played
    by the code before the change and after it, a Clause said alike in several readings one Clause read by each; and
    each Language pair it read, in its plan's order."""

    benchmark: Literal["translation"]
    before: ViewerTranslationSide
    after: ViewerTranslationSide
    pairs: tuple[ViewerLanguagePair, ...]


# What the Viewer shows of a run, of the benchmark it read.
type SentToViewer = ViewerDiarizationRun | ViewerTranslationRun


def written(viewed: ViewerFile | SentToViewer) -> str:
    """`viewed` as its file holds it, or as the Viewer sends it, in today's layout, which `read_viewer_file` reads back;
    every message as it was sent."""
    return json.dumps({"layout": LAYOUT, **dataclasses.asdict(viewed)})


def read_viewer_file[T: (ViewerDiarizationSide, ViewerTranslationSide, ViewerDiarizationRun, ViewerTranslationRun)](
    kept: str, as_: type[T]
) -> T:
    """A Viewer file, or what the Viewer sends, as `written` wrote it; fails with ValueError for any text `written`
    didn't write as `as_` in its layout, such as a file in another layout or of the other benchmark."""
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
