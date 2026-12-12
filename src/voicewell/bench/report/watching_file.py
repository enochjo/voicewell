"""The Watching file: one per Bench run, kept in its Report for Watching, which shows the newest run's of each language. Its shape is defined here once, as the typed records the Bench writes and reads it through; Watching's
types are generated from them by `typescript`, which scripts/watching_file_types.py keeps in the Watching page."""

import dataclasses
import inspect
import json
import types
import typing
from dataclasses import dataclass
from typing import Any, Literal, TypeAliasType

from voicewell.bench.clip_set import AnswerLine, RecordingClock, TestClip
from voicewell.bench.scoring import (
    ERASURE,
    FINAL_SLOWEST,
    FINAL_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FIRST_SHOWN_TYPICAL,
    HEADLINE,
    TRANSLATION_CLOSENESS,
    ClipResult,
    Measure,
)
from voicewell.played_table import Moment, PlayedTable, Received

# The Measures the Watching page shows at its top (spec #615), Translation closeness too when a run translated.
SHOWN: tuple[Measure, ...] = (HEADLINE, FIRST_SHOWN_TYPICAL, FIRST_SHOWN_SLOWEST, FINAL_TYPICAL, FINAL_SLOWEST, ERASURE)

# How a run read what was said: as heard, in English, or translated into Korean.
type Language = Literal["english", "korean"]


@dataclass(frozen=True)
class WatchedPhone(RecordingClock):
    """A Phone of a Test clip: where the session's moments fall in its Recording, as its Recording clock says; its
    name; its Recording's file; and every message it received, as sent, with when it arrived, in seconds on the
    session's clock."""

    name: str
    recording_file: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class WatchedClip:
    """A Test clip as Watching shows it: its Scenario and name; each of its Phones, Phone 1 first; its Answer key, on
    Phone 1's clock; its Measures, each said as the summary says it; and its Intestines, each moment on the session's
    clock, in the order said."""

    scenario: str
    name: str
    phones: tuple[WatchedPhone, ...]
    answer_key: tuple[AnswerLine, ...]
    measures: tuple[str, ...]
    intestines: tuple[Moment, ...]


@dataclass(frozen=True)
class WatchingFile:
    """A Bench run as Watching shows it: when it started, as a person reads a time, its branch, its language, the name
    of the candidate build it heard as, and each Test clip it played, in order."""

    started: str
    branch: str
    language: Language
    candidate: str
    clips: tuple[WatchedClip, ...]


def watched_clip(clip: TestClip, played: PlayedTable, result: ClipResult) -> WatchedClip:
    """`clip`, `played`, as Watching shows it: what each of its Phones received, its `result` and its Intestines."""
    shown = (*SHOWN, TRANSLATION_CLOSENESS) if TRANSLATION_CLOSENESS in result.measures else SHOWN
    return WatchedClip(
        clip.scenario,
        clip.name,
        tuple(
            WatchedPhone(
                **vars(phone.recording_clock), name=name, recording_file=str(phone.file), received=played.received[name]
            )
            for name, phone in clip.phones.items()
        ),
        clip.answer_key,
        tuple(measure.said_with_its_limit(result[measure]) for measure in shown),
        played.intestines,
    )


def watching_file_json(watching: WatchingFile) -> dict[str, Any]:
    """`watching` as JSON, as its file holds it and Watching is sent it; every message as it was sent."""
    return dataclasses.asdict(watching)


def written(watching: WatchingFile) -> str:
    """`watching` as its file holds it, which `read` reads back."""
    return json.dumps(watching_file_json(watching))


def read(kept: str) -> WatchingFile:
    """A Watching file, as `written` wrote it; fails with ValueError for any text `written` didn't write in today's
    layout."""
    try:
        run: WatchingFile = _read(WatchingFile, json.loads(kept))
    except (KeyError, TypeError) as wrong:
        raise ValueError(f"not a Watching file in today's layout: {wrong!r}") from wrong
    return run


def recording_file(run: WatchingFile, clip: str, phone: str) -> str | None:
    """The file of the Recording of Phone `phone` in Test clip `clip` of `run`, or None if it has no such Phone."""
    files = {(each.name, kept.name): kept.recording_file for each in run.clips for kept in each.phones}
    return files.get((clip, phone))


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
    if hint in (int, str) and type(kept) is hint:
        return kept
    raise ValueError(f"{kept!r} is no {hint}")


# Where the Phone link's browser half sits, from the Watching page.
_PHONE_LINK = "../../../../../phone_page/src/phone_link"


def typescript() -> str:
    """The Watching file's shape as TypeScript: a type for each record and named type, each before what uses it,
    `WatchingFile` last, a Phone's messages the Phone link's own ToPhone. The same definitions always give the same
    text."""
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
        simple = {float: "number", int: "number", str: "string", types.NoneType: "null"}
        return simple[hint]

    named(WatchingFile)
    return f'import type {{ ToPhone }} from "{_PHONE_LINK}";\n\n' + "\n".join(defined.values())


def _doc_comment(definition: type) -> str:
    lines = inspect.cleandoc(definition.__doc__ or "").splitlines()
    return "/**\n" + "".join(f" * {line}\n" if line else " *\n" for line in lines) + " */\n"
