"""The Watching file: one per played side of a reading, kept beside its results.json, and what Watching sends
its page of a whole run. Both shapes are defined here once, in one layout; the Watching page's types are generated from
them, and the page only draws them."""

import dataclasses
import inspect
import json
import types
import typing
from dataclasses import dataclass
from typing import Any, Literal, TypeAliasType

from voicewell.bench.timed_turns import Turn
from voicewell.played_table import Moment, Received

# The Watching file's name in a side's folder.
WATCHING_FILE = "watching.json"
# Today's layout, written into every Watching file, so a file kept by older code is refused rather than read wrongly.
_LAYOUT = 6


@dataclass(frozen=True)
class RecordingClock:
    """Where the session's moments fall in a Phone's Recording, which starts at its tap, on its own clock: the
    session's moment `t`, in seconds, is its Recording's second
    `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap."""

    recording_at_session_start: float
    recording_seconds_per_session_second: float


@dataclass(frozen=True)
class WatchedPhone(RecordingClock):
    """A Phone of a Test clip: where the session's moments fall in its Recording, as its Recording clock says; its
    name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds on
    the session's clock."""

    name: str
    recording_file: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class ShownFigure:
    """One figure of a Measure as Watching shows it: its name, such as typical; its value with its unit, or none; and
    whether it is beyond its Measure's limit."""

    name: str
    value: str
    beyond: bool


@dataclass(frozen=True)
class ScoredMeasure:
    """One Measure of a row: what it means, said plainly; its figures; and the limit beside them as said, or None for
    none."""

    name: str
    meaning: str
    figures: tuple[ShownFigure, ...]
    limit: str | None


@dataclass(frozen=True)
class ScoredRow:
    """One row of a Test clip's scores, the picked Moments or the plain turns beside them: its name, its turns, the
    words said in them and how many came out wrong; its headline, the Measures Watching shows first, each by its first
    figure; and every Measure the plan shows, the headline's first. Every row holds the same Measures in one order."""

    row: str
    turns: int
    words_said: int
    wrong_words: int
    headline: tuple[ScoredMeasure, ...]
    measures: tuple[ScoredMeasure, ...]


@dataclass(frozen=True)
class WrongWord:
    """A word said that a Test clip's reader was shown wrong, as scoring found it: missed, misheard, or shown right as
    another person's; its Answer key turn, counted from 0; the word as said, cleaned up as scored, and when, on the first
    Phone's clock; and what was shown in its place and under which voice, nothing and None when missed."""

    kind: Literal["missed", "misheard", "wrong person"]
    turn: int
    said: str
    start_s: float
    end_s: float
    shown: str
    voice: str | None


@dataclass(frozen=True)
class ShownLine:
    """A Saved line a Test clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
    heard, its first word's start to its last word's end, on the first Phone's clock; its First shown, the typical wait
    from saying one of its words shown right to that word first showing, or None for none shown right; and whether
    that is past the limit First shown is held to."""

    voice: str
    words: str
    start_s: float
    end_s: float
    first_shown_s: float | None
    slow: bool


@dataclass(frozen=True)
class SpeakerVoices:
    """An Answer key speaker of a Test clip, as scoring matched them with words free to be any voice's: each Temporary
    voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
    were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown."""

    speaker: str
    voices: tuple[str, ...]
    words_shown: int


@dataclass(frozen=True)
class WatchedClip:
    """A Test clip as Watching shows it: its situation and name; each of its Phones, the first Phone first; its Answer
    key, on the first Phone's clock; its scores over its own turns, row by row; every word it was shown wrong, in the
    order said; each line it was shown, in the order heard; who is who, each speaker in the order first said; and its
    Intestines, each moment on the session's clock, in the order said."""

    situation: str
    name: str
    phones: tuple[WatchedPhone, ...]
    answer_key: tuple[Turn, ...]
    scores: tuple[ScoredRow, ...]
    wrong_words: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    intestines: tuple[Moment, ...]


@dataclass(frozen=True)
class WatchedClause:
    """One Clause of a Translation stretch as first shown: the English heard that it came from; its Korean; when the
    last of those words was said and when it first showed, in seconds of its stretch; and its Lag and Meaning score, as
    its side's results keep them, rounded."""

    english: str
    korean: str
    said_s: float
    shown_s: float
    lag_s: float
    meaning_score: float


@dataclass(frozen=True)
class WatchedStretch:
    """A Translation stretch as Watching shows it: its place, by the picker's value for it, and as its side's results
    key it, its meeting, from and to, in seconds of the meeting, and its Moments' turns; each Clause first shown, in the
    order said; and every message its reader's Phone was sent, with when, in seconds of the stretch."""

    place: str
    meeting: str
    from_s: float
    to_s: float
    moments: tuple[int, ...]
    clauses: tuple[WatchedClause, ...]
    received: tuple[Received, ...]


@dataclass(frozen=True)
class WatchedSide:
    """A played side as Watching shows it: the plan it read, and when the side started, as an ISO time."""

    plan: str
    started: str


@dataclass(frozen=True)
class WatchedHearingSide(WatchedSide):
    """A played Hearing side as Watching shows it, with each Test clip it played, in order."""

    clips: tuple[WatchedClip, ...]


@dataclass(frozen=True)
class WatchedTranslationSide(WatchedSide):
    """A played Translation side as Watching shows it, with each stretch it played, in order."""

    stretches: tuple[WatchedStretch, ...]


# A side's Watching file, of the route it played.
type WatchingFile = WatchedHearingSide | WatchedTranslationSide


@dataclass(frozen=True)
class WholeRunMark:
    """How one figure of a whole run moved from before to after, as the run's comparison judges it: the row it is of,
    or None for a route with no rows; its name as said, such as "First shown, typical"; its value on each side with its
    unit, or none; whether it got better, worse or stayed about the same; and the limit it is held to as said, or None
    for none."""

    row: str | None
    name: str
    before: str
    after: str
    moved: Literal["better", "worse", "about the same"]
    limit: str | None


# Each kind of Flag, by its name in the Flags list.
type FlagKind = Literal[
    "Missed words",
    "Misheard",
    "Wrong person",
    "Voice split",
    "Haiku explained instead of translating",
    "Left in English",
    "Meaning strayed",
    "Slow to appear",
]
# A Flag on the after side alone, on both sides, or on the before side alone.
type FlagStatus = Literal["new", "still there", "fixed"]


@dataclass(frozen=True)
class Flag:
    """One thing a run got wrong that a reader would notice: its kind; whether new, still there or fixed; its Test clip
    or stretch, by picker value, and when on its clock, a Clause from said to first shown; what was really said, by
    whom, or its English; and what each side showed in its place, flagged there or not, nothing for none, None for a
    side that played no such turn or said no such Clause."""

    kind: FlagKind
    status: FlagStatus
    place: str
    from_s: float
    to_s: float
    said: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class WatchedRun:
    """What Watching shows of a run, whichever route it read: the run folder's name; the run a reused before side was
    first played in, or None; how each figure of the whole run moved; and the run's Flags, in the order they happened."""

    run: str
    kept_from: str | None
    whole_run: tuple[WholeRunMark, ...]
    flags: tuple[Flag, ...]


@dataclass(frozen=True)
class WatchedHearingRun(WatchedRun):
    """A Hearing run as Watching shows it, with the Watching file of each side, played by the code before the change
    and after it."""

    route: Literal["hearing"]
    before: WatchedHearingSide
    after: WatchedHearingSide


@dataclass(frozen=True)
class WatchedTranslationRun(WatchedRun):
    """A Translation run as Watching shows it, with the Watching file of each side, played by the code before the
    change and after it."""

    route: Literal["translation"]
    before: WatchedTranslationSide
    after: WatchedTranslationSide


# What Watching shows of a run, of the route it read.
type Watched = WatchedHearingRun | WatchedTranslationRun


def written(watching: WatchingFile | Watched) -> str:
    """`watching` as its file holds it, or as Watching sends it, in today's layout, which `read_watching` reads back;
    every message as it was sent."""
    return json.dumps({"layout": _LAYOUT, **dataclasses.asdict(watching)})


def read_watching[T: (WatchedHearingSide, WatchedTranslationSide, WatchedHearingRun, WatchedTranslationRun)](
    kept: str, as_: type[T]
) -> T:
    """A Watching file, or what Watching sends, as `written` wrote it; fails with ValueError for any text `written`
    didn't write as `as_` in today's layout, such as a file kept by older code or of the other route."""
    try:
        read = json.loads(kept)
        if read["layout"] != _LAYOUT:
            raise ValueError(f"a Watching file in layout {read['layout']}, not today's {_LAYOUT}")
        watching: T = _read(as_, read)
    except (KeyError, TypeError) as wrong:
        raise ValueError(f"not a Watching file in today's layout: {wrong!r}") from wrong
    return watching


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


# Where the Phone link's browser half sits, from the Watching page.
_PHONE_LINK = "../../../../../phone_page/src/phone_link"


def typescript() -> str:
    """What Watching is sent, as TypeScript, `Watched` last, a Phone's messages the Phone link's own ToPhone. The same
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

    named(Watched)
    return f'import type {{ ToPhone }} from "{_PHONE_LINK}";\n\n' + "\n".join(defined.values())


def _doc_comment(definition: type) -> str:
    lines = inspect.cleandoc(definition.__doc__ or "").splitlines()
    return "/**\n" + "".join(f" * {line}\n" if line else " *\n" for line in lines) + " */\n"
