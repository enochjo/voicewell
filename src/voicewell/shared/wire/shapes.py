import dataclasses
import functools
import math
import re
import types
import typing
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import IntEnum
from itertools import chain
from typing import NewType, TypeAliasType, Union

from voicewell.shared.keys import Key


def kind_of(record: type) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", record.__name__).lower()


def named(fields: Iterable[str]) -> str:
    return ", ".join(sorted(fields))


type Holds = Plain | Words | Records | List | ByName | OrNone


@dataclass(frozen=True)
class Plain:
    read: Callable[[object], object]
    from_text: Callable[[str], object]
    says: str
    named: str
    schema: Mapping[str, object]


@dataclass(frozen=True)
class Words:
    words: tuple[str, ...]


@dataclass(frozen=True)
class Records:
    records: tuple[type, ...]


@dataclass(frozen=True)
class List:
    each: Holds


@dataclass(frozen=True)
class ByName:
    each: Holds


@dataclass(frozen=True)
class OrNone:
    one: Holds


def _text(value: object) -> str:
    if isinstance(value, str):
        value.encode()
        return value
    raise ValueError(f"a {type(value).__name__} isn't text")


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"this {type(value).__name__} isn't a number")
    return float(value)


def _whole_number(value: object) -> int:
    number = _number(value)
    if not number.is_integer():
        raise ValueError("this number isn't a whole number")
    return value if isinstance(value, int) else int(number)


def _whole_number_in(text: str) -> int:
    if not text.isdecimal():
        raise ValueError("this text isn't a whole number")
    return int(text)


def _yes_or_no(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError(f"a {type(value).__name__} isn't yes or no")


def _exact_number(value: object) -> Decimal:
    return Decimal(
        value if isinstance(value, str) else str(_whole_number(value) if isinstance(value, int) else _number(value))
    )


def _time(value: object) -> datetime:
    read = datetime.fromisoformat(_text(value))
    if read.tzinfo is None:
        raise ValueError("a time has no time zone")
    return read.astimezone(UTC)


_TEXT: Mapping[str, object] = {"type": "string"}
_NUMBER: Mapping[str, object] = {"type": "number"}
_WHOLE_NUMBER: Mapping[str, object] = {"type": "integer"}
_PLAIN: Mapping[object, Plain] = {
    str: Plain(_text, str, "text", named="text", schema=_TEXT),
    float: Plain(_number, float, "a number", named="number", schema=_NUMBER),
    int: Plain(_whole_number, _whole_number_in, "a whole number", named="whole_number", schema=_WHOLE_NUMBER),
    bool: Plain(_yes_or_no, str, "yes or no", named="yes_or_no", schema={"type": "boolean"}),
    Decimal: Plain(_exact_number, str, "a number", named="text", schema=_TEXT),
    Key: Plain(lambda value: Key(_text(value)), str, "text", named="text", schema=_TEXT),
    datetime: Plain(_time, str, "a time", named="text", schema=_TEXT),
    timedelta: Plain(
        lambda value: timedelta(seconds=_number(value)), float, "a number", named="number", schema=_NUMBER
    ),
}


@functools.cache
def held(hint: object) -> Holds:
    if isinstance(hint, TypeAliasType | NewType):
        return held(hint.__value__ if isinstance(hint, TypeAliasType) else hint.__supertype__)
    if hint in _PLAIN:
        return _PLAIN[hint]
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        return Records((hint,))
    if isinstance(hint, type) and issubclass(hint, IntEnum):
        schema = {**_WHOLE_NUMBER, "enum": [one.value for one in hint]}
        return Plain(
            lambda value: hint(_whole_number(value)),
            _whole_number_in,
            "a whole number",
            named="whole_number",
            schema=schema,
        )
    return _held_by_arguments(hint)


def _held_by_arguments(hint: object) -> Holds:
    origin, parts = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Literal:
        return Words(parts)
    if origin is tuple and parts[1:] == (...,):
        return List(held(parts[0]))
    if origin is Mapping and parts[0] is str:
        return ByName(held(parts[1]))
    if origin in (Union, types.UnionType):
        one = _one_of([held(part) for part in parts if part is not types.NoneType])
        return OrNone(one) if types.NoneType in parts else one
    raise TypeError(f"no record can hold a {hint}")


def _one_of(each: Sequence[Holds]) -> Holds:
    if len(each) == 1:
        return each[0]
    plain = [one for one in each if isinstance(one, Plain)]
    if len(plain) == len(each) and all(one == plain[0] for one in plain):
        return plain[0]
    records = [one.records for one in each if isinstance(one, Records)]
    if len(records) == len(each):
        return Records(tuple(chain.from_iterable(records)))
    words = [one.words for one in each if isinstance(one, Words)]
    if len(words) == len(each):
        return Words(tuple(chain.from_iterable(words)))
    raise TypeError("no record can hold any one of these")


def may_be_none(holds: Holds) -> bool:
    match holds:
        case OrNone():
            return True
        case Plain() | Words() | Records() | List() | ByName():
            return False


@dataclass(frozen=True)
class FieldRead:
    holds: "Holds"
    has_default: bool


def records_in(hint: object) -> tuple[type, ...]:
    holds = held(hint)
    assert isinstance(holds, Records), f"{hint} is neither a record nor one of several"
    return holds.records


def fields_of(record: type) -> Mapping[str, FieldRead]:
    return _fields_read_once(record)


@functools.cache
def _fields_read_once(record: type) -> Mapping[str, FieldRead]:
    hints = typing.get_type_hints(record)
    return {
        field.name: FieldRead(held(hints[field.name]), has_default=field.default is not dataclasses.MISSING)
        for field in dataclasses.fields(record)
    }


def fields_beside_a_kind(record: type) -> Mapping[str, FieldRead]:
    fields = fields_of(record)
    assert "kind" not in fields, f"{record.__name__} has a field where its kind is written"
    return fields
