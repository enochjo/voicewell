"""The Watching file: one per played side of a Hearing reading, kept beside its results.json, which Watching shows. Its
shape is defined here once, and which of a row's scores it shows first; the Watching page's types are generated from
it, and the page only draws them."""

import dataclasses
import inspect
import json
import types
import typing
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal, TypeAliasType

from voicewell.bench.hearing.clip_set import TestClip
from voicewell.bench.measure import Measure
from voicewell.bench.plan import AskedMeasure
from voicewell.bench.timed_turns import Turn
from voicewell.played_table import Moment, PlayedTable, Received

# The Watching file's name in a side's folder.
WATCHING_FILE = "watching.json"
# The Measures Watching shows first, in this order, each by its first figure, where the plan shows them.
_HEADLINE = ("tcpWER", "First shown", "Final", "Erasure")
# Which side of a reading a Watching file was played by: the code before the change, or after it.
type Side = Literal["before", "after"]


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
class WatchedClip:
    """A Test clip as Watching shows it: its situation and name; each of its Phones, the first Phone first; its Answer
    key, on the first Phone's clock; its scores over its own turns, row by row; and its Intestines, each moment on the
    session's clock, in the order said."""

    situation: str
    name: str
    phones: tuple[WatchedPhone, ...]
    answer_key: tuple[Turn, ...]
    scores: tuple[ScoredRow, ...]
    intestines: tuple[Moment, ...]


@dataclass(frozen=True)
class WatchingFile:
    """A played side as Watching shows it: the plan it read, when the side started, as an ISO time, and each Test clip
    it played, in order."""

    plan: str
    started: str
    clips: tuple[WatchedClip, ...]


@dataclass(frozen=True)
class Watched(WatchingFile):
    """What Watching shows: a Watching file, with the run folder it is kept in, which side of that run it is, and the
    run a reused before side was first played in, or None."""

    run: str
    side: Side
    kept_from: str | None


def watched_clip(clip: TestClip, played: PlayedTable) -> WatchedClip:
    """`clip`, `played`, as Watching shows it, its scores not yet given: what each of its Phones received, and its
    Intestines."""
    return WatchedClip(
        clip.situation,
        clip.name,
        tuple(
            WatchedPhone(
                phone.clock_offset - phone.taps_at_own_clock,
                1 + phone.drift_ppm / 1e6,
                name=phone.name,
                recording_file=str(clip.recording_of(phone)),
                received=played.received[phone.name],
            )
            for phone in clip.phones
        ),
        clip.answer_key,
        (),
        played.intestines,
    )


def watched_row(
    row: Mapping[str, Any], asked: Sequence[AskedMeasure], offered: Mapping[str, Measure[Any]]
) -> ScoredRow:
    """A row of a Test clip's results, as the Bench writes it, holding figures for each Measure `asked`, each one of
    `offered`, as Watching shows it."""
    measures = sorted(
        (_scored_measure(row, each, offered[each.name]) for each in asked),
        key=lambda measure: _HEADLINE.index(measure.name) if measure.name in _HEADLINE else len(_HEADLINE),
    )
    headline = tuple(replace(each, figures=each.figures[:1]) for each in measures if each.name in _HEADLINE)
    return ScoredRow(row["row"], row["turns"], row["words_said"], row["wrong_words"], headline, tuple(measures))


def _scored_measure(row: Mapping[str, Any], asked: AskedMeasure, measure: Measure[Any]) -> ScoredMeasure:
    figures = {name: value for name, value in row[asked.name].items() if name != "limit"}
    limit, beyond = measure.held_to(figures, asked.limit)
    return ScoredMeasure(
        asked.name, measure.meaning, tuple(_figure(name, value, beyond[name]) for name, value in figures.items()), limit
    )


def _figure(name: str, value: float | None, beyond: bool) -> ShownFigure:
    """As typical, 1.7 s for a figure in seconds, named `typical_s`; as share, 0.2 for another."""
    said = name.removesuffix("_s").replace("_", " ")
    if value is None:
        return ShownFigure(said, "none", beyond)
    return ShownFigure(said, f"{round(value, 2):g}{' s' * name.endswith('_s')}", beyond)


def written(watching: WatchingFile) -> str:
    """`watching` as its file holds it, and as Watching is sent it, which `read_watching` reads back; every message as it was
    sent."""
    return json.dumps(dataclasses.asdict(watching))


def read_watching[T: WatchingFile](kept: str, as_: type[T]) -> T:
    """A Watching file, or what Watching is sent, as `written` wrote it; fails with ValueError for any text `written`
    didn't write in today's layout."""
    try:
        watching: T = _read(as_, json.loads(kept))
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
_PHONE_LINK = "../../../../../../phone_page/src/phone_link"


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
