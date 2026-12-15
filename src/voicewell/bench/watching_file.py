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
_LAYOUT = 10
# The layout before Watching files named their languages, still read, its words as of the run's one Language pair.
_LAYOUT_NAMING_NO_LANGUAGES = 7
# The layout before Hearing's Answer keys named each speaker's language and its Intestines each Bubble's, still read,
# every speaker's language its run's one spoken language, and no Bubble's language told.
_LAYOUT_NAMING_NO_SPEAKERS_LANGUAGES = 8
# The layout before readings kept a judgement since dropped, still read, its shape today's; today's own files that kept
# it are read without it.
_LAYOUT_SHAPED_AS_TODAYS = 9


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
class WatchedReading:
    """What one reader of a Clause was shown as it first showed: the Reading language, by its code; the text; when it
    first showed, in seconds of its stretch; and its Lag and Meaning score, as its side's results keep them, rounded."""

    language: str
    text: str
    shown_s: float
    lag_s: float
    meaning_score: float


@dataclass(frozen=True)
class WatchedClause:
    """One Clause of a Translation stretch: the language it was said in, by its code; the words heard that it came
    from, as said; when the last of them was said, in seconds of its stretch; and what each reader of another language
    was shown for it, one reading per Reading language, in the run's order."""

    spoken: str
    said: str
    said_s: float
    readings: tuple[WatchedReading, ...]


@dataclass(frozen=True)
class WatchedReader:
    """A reader's Phone in a Translation stretch: the Language pair it read, by its codes, and every message it was
    sent, with when, in seconds of the stretch."""

    spoken: str
    reading: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class WatchedStretch:
    """A Translation stretch as Watching shows it: its place, by the picker's value for it, and as its side's results
    key it, its meeting, from and to, in seconds of the meeting, and its Moments' turns; each Clause, in the order said;
    and each reader's Phone, one for each Language pair played over it."""

    place: str
    meeting: str
    from_s: float
    to_s: float
    moments: tuple[int, ...]
    clauses: tuple[WatchedClause, ...]
    readers: tuple[WatchedReader, ...]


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
    """How one figure of a whole run moved, as its reading's comparison judges it: its reading's spoken and Reading
    languages' codes, the latter None on Hearing; its row, None on a route with none; its name, such as "First shown,
    typical"; its value on each side with its unit, or none; better, worse or about the same; and its limit as said, or
    None."""

    spoken: str
    reading: str | None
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
    "Wrong language",
    "Haiku explained instead of translating",
    "Left untranslated",
    "Meaning strayed",
    "Slow to appear",
]
# A Flag on the after side alone, on both sides, or on the before side alone.
type FlagStatus = Literal["new", "still there", "fixed"]


@dataclass(frozen=True)
class Flag:
    """One thing a run got wrong that a reader would notice: its kind; new, still there or fixed; its reading's spoken
    and Reading languages' codes, the latter None on Hearing; its Test clip or stretch, by picker value, and when on its
    clock; what was really said, by whom on Hearing; and what each side showed in its place, flagged or not, nothing for
    none, None for a side that played no such turn or said no such Clause."""

    kind: FlagKind
    status: FlagStatus
    spoken: str
    reading: str | None
    place: str
    from_s: float
    to_s: float
    said: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class WatchedLanguage:
    """A language of a run: its code, and its name in English, as Watching labels it."""

    code: str
    name: str


# How a reading moved, as its square in the first view's grid says: by its three headline Measures, worse if any got
# worse, else better if any got better; a Language pair with no Meaning-strayed limit yet that held steady, no limit yet.
type SquareMoved = Literal["worse", "better", "about the same", "no limit yet", "not played"]


@dataclass(frozen=True)
class FirstSquare:
    """One reading's square in the first view's grid: its spoken and Reading languages' codes, the latter None on
    Hearing; its name, such as "English read in Korean"; how it moved; how many of its Flags are new; and the first
    Test clip or stretch it played, by its picker value, None for a reading not played."""

    spoken: str
    reading: str | None
    name: str
    moved: SquareMoved
    new_flags: int
    place: str | None


@dataclass(frozen=True)
class FirstCard:
    """A reading that moved, as the first view's card shows it: its languages and name, as its square has them;
    whether it got worse or better; how many of its Flags are new; and only its headline figures that moved."""

    spoken: str
    reading: str | None
    name: str
    moved: Literal["worse", "better"]
    new_flags: int
    marks: tuple[WholeRunMark, ...]


@dataclass(frozen=True)
class FirstView:
    """What a run shows first, in Watching and at the end of scripts/bench: its one-line verdict; its grid, the codes
    of the languages said in down the side and those read in along the top, none on Hearing, whose squares are one per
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
class WatchedRun:
    """What Watching shows of a run, whichever route it read: the run folder's name; the run a reused before side was
    first played in, or None; every language the run said or read, spoken ones first, in its plan's order; the codes of
    those it said; how each figure of each reading moved; the run's Flags, each reading's in the order they happened,
    its readings in its plan's order; and what it shows first."""

    run: str
    kept_from: str | None
    languages: tuple[WatchedLanguage, ...]
    spoken: tuple[str, ...]
    whole_run: tuple[WholeRunMark, ...]
    flags: tuple[Flag, ...]
    first_view: FirstView


@dataclass(frozen=True)
class WatchedHearingRun(WatchedRun):
    """A Hearing run as Watching shows it, with the Watching file of each side, played by the code before the change
    and after it."""

    route: Literal["hearing"]
    before: WatchedHearingSide
    after: WatchedHearingSide


@dataclass(frozen=True)
class WatchedPair:
    """A Language pair a Translation run read, by its codes, and the Meaning score past which its Clauses strayed, None
    while it has no limit yet."""

    spoken: str
    reading: str
    meaning_strayed_past: float | None


@dataclass(frozen=True)
class WatchedTranslationRun(WatchedRun):
    """A Translation run as Watching shows it, with every reading's Watching files joined into one of each side, played
    by the code before the change and after it, a Clause said alike in several readings one Clause read by each; and
    each Language pair it read, in its plan's order."""

    route: Literal["translation"]
    before: WatchedTranslationSide
    after: WatchedTranslationSide
    pairs: tuple[WatchedPair, ...]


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


def read_side[T: (WatchedHearingSide, WatchedTranslationSide)](
    kept: str, as_: type[T], spoken: str, reading: str | None
) -> T:
    """A side's Watching file of `spoken` read in `reading`, None on Hearing, written today or in an older layout still
    read, as today's; fails with ValueError as `read_watching` does for any other."""
    try:
        read = json.loads(kept)
        if read["layout"] in (
            _LAYOUT_NAMING_NO_LANGUAGES,
            _LAYOUT_NAMING_NO_SPEAKERS_LANGUAGES,
            _LAYOUT_SHAPED_AS_TODAYS,
        ):
            if read["layout"] == _LAYOUT_NAMING_NO_LANGUAGES and as_ is WatchedTranslationSide and reading is not None:
                read["stretches"] = [_stretch_naming_its_languages(each, spoken, reading) for each in read["stretches"]]
            if read["layout"] != _LAYOUT_SHAPED_AS_TODAYS and as_ is WatchedHearingSide:
                read["clips"] = [_clip_naming_speakers_languages(each, spoken) for each in read["clips"]]
            read = {**read, "layout": _LAYOUT}
    except (KeyError, TypeError) as wrong:
        raise ValueError(f"not a Watching file in today's layout: {wrong!r}") from wrong
    return read_watching(json.dumps(read), as_)


def _clip_naming_speakers_languages(clip: dict[str, Any], spoken: str) -> dict[str, Any]:
    """A Test clip kept by code before Answer keys named each speaker's language, said in `spoken`, as today's layout
    keeps it: every speaker speaking `spoken`, and no Bubble's language told in its Intestines."""
    return {
        **clip,
        "answer_key": [{**turn, "language": spoken} for turn in clip["answer_key"]],
        "intestines": [{**moment, "bubble_language": None} for moment in clip["intestines"]],
    }


def _stretch_naming_its_languages(stretch: dict[str, Any], spoken: str, reading: str) -> dict[str, Any]:
    """A stretch kept by code before Watching files named their languages, its English said in `spoken` and its Korean
    read in `reading`, as today's layout keeps it."""
    received = stretch.pop("received")
    return {
        **stretch,
        "clauses": [
            {
                "spoken": spoken,
                "said": clause["english"],
                "said_s": clause["said_s"],
                "readings": [
                    {
                        "language": reading,
                        "text": clause["korean"],
                        "shown_s": clause["shown_s"],
                        "lag_s": clause["lag_s"],
                        "meaning_score": clause["meaning_score"],
                    }
                ],
            }
            for clause in stretch["clauses"]
        ],
        "readers": [{"spoken": spoken, "reading": reading, "received": received}],
    }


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


# The Phone page's one doorway for another page that shows it, from the Watching page.
_PHONE_PAGE_SHOWN_ELSEWHERE = "../../../../../phone_page/src/shown_elsewhere"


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
    return f'import type {{ ToPhone }} from "{_PHONE_PAGE_SHOWN_ELSEWHERE}";\n\n' + "\n".join(defined.values())


def _doc_comment(definition: type) -> str:
    lines = inspect.cleandoc(definition.__doc__ or "").splitlines()
    return "/**\n" + "".join(f" * {line}\n" if line else " *\n" for line in lines) + " */\n"
