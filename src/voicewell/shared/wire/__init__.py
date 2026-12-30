import argparse
import dataclasses
import json
import sqlite3
import typing
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import ClassVar, Literal, NoReturn, Protocol, assert_never

from typing_extensions import TypeForm

from voicewell.shared.tasks import WentWrong
from voicewell.shared.wire.printed import json_schema, typescript
from voicewell.shared.wire.shapes import (
    ByName,
    Holds,
    List,
    OrNone,
    Plain,
    Records,
    Words,
    fields_beside_a_kind,
    fields_of,
    kind_of,
    may_be_none,
    named,
    records_in,
)

__all__ = [
    "NotRead",
    "Unread",
    "Unreadable",
    "json_schema",
    "kind_of",
    "read_answer",
    "read_any_version",
    "read_by_name",
    "read_each_answer",
    "read_exactly",
    "read_rows",
    "read_words",
    "typescript",
    "written",
]

type _ReadsARecord = Callable[[tuple[type, ...], object], object]


@typing.runtime_checkable
class _Record(Protocol):
    __dataclass_fields__: ClassVar[dict[str, dataclasses.Field[object]]]


@dataclass(frozen=True)
class Unread:
    as_it_came: str


@dataclass(frozen=True)
class Unreadable(WentWrong):
    pass


class NotRead(ValueError):
    def __init__(self, wrong: Mapping[str, str]) -> None:
        super().__init__("; ".join(f"{name} {why}" for name, why in wrong.items()))
        self.wrong = wrong


@dataclass(frozen=True)
class _Wrong(WentWrong):
    why: str


@dataclass(frozen=True)
class _Told[One]:
    record: type[One]
    given: Mapping[str, object]


def written(record: _Record) -> str:
    return json.dumps(record, default=_as_json, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read_exactly[One](text: str, one_of: TypeForm[One]) -> One | Unreadable:
    try:
        return _exactly(records_in(one_of), json.loads(text))
    except (ValueError, ArithmeticError, RecursionError):
        return Unreadable()


def read_any_version[One](said: bytes | str | Unread, one_of: TypeForm[One]) -> One:
    with _wrong_numbers_refused():
        return _any_version(records_in(one_of), _held_in(said))


def read_answer[One](said: bytes | str | Unread, one_of: TypeForm[One]) -> One:
    with _wrong_numbers_refused():
        return _answer(records_in(one_of), _held_in(said))


def read_each_answer[One](text: str, a: type[One]) -> Sequence[One]:
    with _wrong_numbers_refused():
        return [_answer((a,), one) for one in _each(json.loads(text))]


def _held_in(said: bytes | str | Unread) -> object:
    held: object = json.loads(said.as_it_came if isinstance(said, Unread) else said)
    return held


def read_rows[One](found: sqlite3.Cursor, a: type[One]) -> list[One]:
    names = [str(column[0]) for column in found.description]
    if missing := fields_of(a).keys() - names:
        raise ValueError(f"no column gives {named(missing)} of {a.__name__}")
    return [read_by_name(dict(zip(names, row, strict=True)), a) for row in found]


def read_words[One](said: argparse.Namespace, a: type[One]) -> One:
    return read_by_name(vars(said), a)


def read_by_name[One](given: Mapping[str, object], a: type[One]) -> One:
    held = {name: _by_name(field.holds, given.get(name)) for name, field in fields_of(a).items()}
    if wrong := {name: value.why for name, value in held.items() if isinstance(value, _Wrong)}:
        raise NotRead(wrong)
    return a(**held)


def _by_name(holds: Holds, value: object) -> object:
    match holds:
        case OrNone(one):
            return None if value is None else _by_name(one, value)
        case Plain(says=says):
            return _by_name_as(says, holds, value)
        case Words() | Records() | List() | ByName():
            return _by_name_as("what it should be", holds, value)


def _by_name_as(wanted: str, holds: Holds, value: object) -> object:
    if value is None:
        return _Wrong("is missing")
    try:
        return _read(holds, _from_text(holds, value), _exactly)
    except (ValueError, ArithmeticError):
        return _Wrong(f"isn't {wanted}")


def _from_text(holds: Holds, value: object) -> object:
    match holds:
        case Plain(from_text=from_text) if isinstance(value, str):
            return from_text(value)
        case Plain() | Words() | Records() | List() | ByName() | OrNone():
            return value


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
            return {"kind": kind_of(record)} | {name: getattr(value, name) for name in fields_beside_a_kind(record)}
        case _:
            assert_never(value)


@contextmanager
def _wrong_numbers_refused() -> Generator[None, None, None]:
    try:
        yield
    except ArithmeticError as wrong:
        raise ValueError(str(wrong)) from wrong


def _read(holds: Holds, value: object, record: _ReadsARecord) -> object:
    match holds:
        case Plain(read):
            return read(value)
        case Words(words):
            return _one_of(words, value)
        case List(each):
            return tuple(_read(each, one, record) for one in _each(value))
        case ByName(each):
            return {name: _read(each, one, record) for name, one in _named(value).items()}
        case OrNone() | Records():
            return _read_whole(holds, value, record)


def _read_whole(holds: OrNone | Records, value: object, record: _ReadsARecord) -> object:
    if isinstance(holds, Records):
        return record(holds.records, value)
    return None if value is None else _read(holds.one, value, record)


def _one_of(words: Sequence[str], value: object) -> str:
    if isinstance(value, str) and value in words:
        return value
    raise ValueError(f"a {type(value).__name__} is none of {named(words)}")


def _each(value: object) -> Sequence[object]:
    return value if isinstance(value, list) else _refused(value, "a list")


def _named(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else _refused(value, "held by name")


def _refused(value: object, wanted: Literal["a list", "held by name"]) -> NoReturn:
    raise ValueError(f"a {type(value).__name__} isn't {wanted}")


def _exactly[One](records: tuple[type[One], ...], value: object) -> One:
    told = _told_by_its_kind(records, value)
    record, given = told.record, told.given
    if given.keys() != fields_beside_a_kind(record).keys():
        raise ValueError(f"{kind_of(record)} doesn't have the fields {named(given)}")
    return record(**_held_by(record, given, _exactly))


def _any_version[One](records: tuple[type[One], ...], value: object) -> One:
    told = _told_by_its_kind(records, value)
    record, given = told.record, told.given
    fields = fields_beside_a_kind(record)
    if missing := [name for name, field in fields.items() if name not in given and not field.has_default]:
        raise ValueError(f"{kind_of(record)} has no {named(missing)}")
    return record(**_held_by(record, given, _any_version))


def _told_by_its_kind[One](records: tuple[type[One], ...], value: object) -> _Told[One]:
    given = dict(_named(value))
    kind = given.pop("kind", None)
    for record in records:
        if kind_of(record) == kind:
            return _Told(record, given)
    raise ValueError(f"its kind is none of {named(map(kind_of, records))}")


def _held_by(record: type, given: Mapping[str, object], reads: _ReadsARecord) -> dict[str, object]:
    return {name: _read(field.holds, given[name], reads) for name, field in fields_of(record).items() if name in given}


def _answer[One](records: tuple[type[One], ...], value: object) -> One:
    (record,), given = records, _named(value)
    held = dict[str, object]()
    for name, field in fields_of(record).items():
        spelled = name if name in given else _in_camel_case(name)
        if spelled not in given and not may_be_none(field.holds):
            raise ValueError(f"{kind_of(record)} has no {named([name])}")
        held[name] = _read(field.holds, given.get(spelled), _answer)
    return record(**held)


def _in_camel_case(name: str) -> str:
    first, *rest = name.split("_")
    return first + "".join(map(str.capitalize, rest))
