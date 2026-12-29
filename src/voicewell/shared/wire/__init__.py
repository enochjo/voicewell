import argparse
import dataclasses
import json
import sqlite3
import typing
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import ClassVar, Literal, Protocol, assert_never

from typing_extensions import TypeForm

from voicewell.shared.wire.printed import json_schema, typescript
from voicewell.shared.wire.shapes import Holds, List, OrNone, Plain, Records, Words, fields_of, kind_of, records_in

__all__ = [
    "NotRead",
    "Unreadable",
    "json_schema",
    "kind_of",
    "read_answer",
    "read_any_version",
    "read_by_name",
    "read_exactly",
    "read_rows",
    "read_words",
    "typescript",
    "written",
]

type _Way = Literal["exactly", "any_version", "answer"]


@typing.runtime_checkable
class _Record(Protocol):
    __dataclass_fields__: ClassVar[dict[str, dataclasses.Field[object]]]


@dataclass(frozen=True)
class Unreadable:
    why: str


class NotRead(ValueError):
    def __init__(self, wrong: Mapping[str, str]) -> None:
        super().__init__("; ".join(f"{name} {why}" for name, why in wrong.items()))
        self.wrong = wrong


@dataclass(frozen=True)
class _Wrong:
    why: str


def written(record: _Record) -> str:
    return json.dumps(record, default=_as_json, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read_exactly[One](text: str, one_of: TypeForm[One]) -> One | Unreadable:
    try:
        return _parsed(text, one_of, "exactly")
    except (ValueError, ArithmeticError, RecursionError) as wrong:
        return Unreadable(str(wrong))


def read_any_version[One](text: str, one_of: TypeForm[One]) -> One:
    return _parsed_or_wrong(text, one_of, "any_version")


def read_answer[One](text: str, one_of: TypeForm[One]) -> One:
    return _parsed_or_wrong(text, one_of, "answer")


def read_rows[One](found: sqlite3.Cursor, a: type[One]) -> list[One]:
    names = [str(column[0]) for column in found.description]
    if missing := fields_of(a).keys() - names:
        raise ValueError(f"no column gives {', '.join(sorted(missing))} of {a.__name__}")
    return [read_by_name(dict(zip(names, row, strict=True)), a) for row in found]


def read_words[One](said: argparse.Namespace, a: type[One]) -> One:
    return read_by_name(vars(said), a)


def read_by_name[One](given: Mapping[str, object], a: type[One]) -> One:
    held = {name: _by_name(holds, given.get(name)) for name, (holds, _) in fields_of(a).items()}
    if wrong := {name: value.why for name, value in held.items() if isinstance(value, _Wrong)}:
        raise NotRead(wrong)
    return a(**held)


def _by_name(holds: Holds, value: object) -> object:
    one = holds.one if isinstance(holds, OrNone) else holds
    if value is None:
        return None if isinstance(holds, OrNone) else _Wrong("is missing")
    try:
        return _read(
            one, one.from_text(value) if isinstance(one, Plain) and isinstance(value, str) else value, "exactly"
        )
    except (ValueError, ArithmeticError):
        return _Wrong(f"isn't {one.says}" if isinstance(one, Plain) else "isn't what it should be")


def _as_json(value: Decimal | datetime | timedelta | _Record) -> object:
    match value:
        case Decimal():
            return str(value)
        case datetime():
            assert value.tzinfo is not None, "a time is written with its time zone"
            return value.astimezone(UTC).isoformat(timespec="milliseconds")
        case timedelta():
            return value.total_seconds()
        case _Record():
            record: type = type(value)
            return {"kind": kind_of(record)} | {name: getattr(value, name) for name in fields_of(record)}
        case _:
            assert_never(value)


def _parsed_or_wrong[One](text: str, one_of: TypeForm[One], way: _Way) -> One:
    try:
        return _parsed(text, one_of, way)
    except ArithmeticError as wrong:
        raise ValueError(str(wrong)) from wrong


def _parsed[One](text: str, one_of: TypeForm[One], way: _Way) -> One:
    return _record(records_in(one_of), json.loads(text), way)


def _read(holds: Holds, value: object, way: _Way) -> object:
    match holds:
        case Plain(read):
            return read(value)
        case Words(words):
            if value not in words:
                raise ValueError(f"{value!r} is none of {', '.join(words)}")
            return value
        case List(each):
            if isinstance(value, list):
                return tuple(_read(each, one, way) for one in value)
            raise ValueError(f"{value!r} isn't a list")
        case OrNone(one):
            return None if value is None else _read(one, value, way)
        case Records(records):
            return _record(records, value, way)


def _record[One](records: tuple[type[One], ...], value: object, way: _Way) -> One:
    given = dict(value) if isinstance(value, dict) else {}
    if way == "answer":
        (record,) = records
        return record(**_held_by_an_answer(record, given))
    kind = given.pop("kind", None)
    for record in records:
        if kind_of(record) == kind:
            _names_enough(record, given, way)
            fields = fields_of(record).items()
            return record(**{name: _read(holds, given[name], way) for name, (holds, _) in fields if name in given})
    raise ValueError(f"{kind!r} is none of {', '.join(map(kind_of, records))}")


def _held_by_an_answer(record: type, given: Mapping[str, object]) -> dict[str, object]:
    held = dict[str, object]()
    for name, (holds, _) in fields_of(record).items():
        spelled = name if name in given else _in_camel_case(name)
        if spelled not in given and not isinstance(holds, OrNone):
            raise ValueError(f"{kind_of(record)} has no {name}")
        held[name] = _read(holds, given.get(spelled), "answer")
    return held


def _in_camel_case(name: str) -> str:
    first, *rest = name.split("_")
    return first + "".join(map(str.capitalize, rest))


def _names_enough(record: type, given: Mapping[str, object], way: _Way) -> None:
    fields = fields_of(record)
    if way == "exactly" and given.keys() != fields.keys():
        raise ValueError(f"{kind_of(record)} doesn't have the fields {', '.join(given)}")
    if missing := [name for name, (_, has_default) in fields.items() if name not in given and not has_default]:
        raise ValueError(f"{kind_of(record)} has no {', '.join(missing)}")
