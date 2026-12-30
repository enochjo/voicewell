import dataclasses
import functools
import json
import math
import re
import textwrap
import types
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import IntEnum
from itertools import chain
from typing import ClassVar, Literal, NewType, Protocol, TypeAliasType, Union, assert_never

from typing_extensions import TypeForm

__all__ = ["kind_of", "read_any_version", "read_exactly", "read_others", "read_row", "typescript", "written"]

type _As = Literal["said", "saved", "others"]


@typing.runtime_checkable
class _Record(Protocol):
    __dataclass_fields__: ClassVar[dict[str, dataclasses.Field[object]]]


def kind_of(record: type) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", record.__name__).lower()


def written(record: _Record) -> str:
    return json.dumps(record, default=_as_json, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read_exactly[One](text: str, one_of: TypeForm[One]) -> One | None:
    try:
        return _record(_records_in(one_of), json.loads(text), read_as="said")
    except (ValueError, ArithmeticError, RecursionError):
        return None


def read_any_version[One](text: str, one_of: TypeForm[One]) -> One:
    return _parsed(text, one_of, read_as="saved")


def read_others[One](text: str | bytes, one_of: TypeForm[One]) -> One:
    return _parsed(text, one_of, read_as="others")


def read_row[One](columns: Mapping[str, object], one: type[One]) -> One:
    hint: object = one
    holds = _held(hint)
    if isinstance(holds, _Records):
        return one(**_held_by(one, columns, read_as="said"))
    return one(*(_read(holds, value, read_as="said") for value in columns.values()))


def typescript(
    constants: Mapping[str, object], types: Sequence[TypeForm[object]], *, printed_in: Mapping[str, Sequence[object]]
) -> str:
    printed = _Printed(printed_in)
    for hint in types:
        printed.type_of(hint)
    exported = [
        f"export const {name} = {printed.constant(value)}{' as const' if isinstance(value, Mapping) else ''};\n"
        for name, value in constants.items()
    ]
    parts = [*printed.types.values()]
    from_read = ["type Named"] * printed.names
    if printed.read:
        from_read += ["oneOf", "type Records"]
        fields = "".join(f"  {kind}: {_literal(each)},\n" for kind, each in printed.read.items())
        parts.append(f"const records: Records = {{\n{fields}}};\n")
    taken = {file: [f"type {name}" for name in sorted(names)] for file, names in printed.taken.items()}
    imports = [
        f'import {{ {", ".join(names)} }} from "./{file}";\n'
        for file, names in {**taken, "read": from_read}.items()
        if names
    ]
    return "\n".join(["".join(imports)] * bool(imports) + [*parts, *exported])


type _Holds = _Plain | _Words | _Records | _List | _OrNone


@dataclass(frozen=True)
class _Plain:
    read: Callable[[object], object]
    named: str
    typescript: str


@dataclass(frozen=True)
class _Words:
    words: tuple[str, ...]


@dataclass(frozen=True)
class _Records:
    records: tuple[type, ...]


@dataclass(frozen=True)
class _List:
    each: _Holds


@dataclass(frozen=True)
class _OrNone:
    one: _Holds


def _text(value: object) -> str:
    if isinstance(value, str):
        value.encode()
        return value
    raise ValueError(f"{value!r} isn't text")


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"{value!r} isn't a number")
    return float(value)


def _whole_number(value: object) -> int:
    number = _number(value)
    if not number.is_integer():
        raise ValueError(f"{value!r} isn't a whole number")
    return value if isinstance(value, int) else int(number)


def _yes_or_no(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError(f"{value!r} isn't yes or no")


def _time(value: object) -> datetime:
    read = datetime.fromisoformat(_text(value))
    if read.tzinfo is None:
        raise ValueError(f"{value!r} has no time zone")
    return read.astimezone(UTC)


_PLAIN: Mapping[object, _Plain] = {
    str: _Plain(_text, "text", "string"),
    float: _Plain(_number, "number", "number"),
    int: _Plain(_whole_number, "whole number", "number"),
    bool: _Plain(_yes_or_no, "yes or no", "boolean"),
    Decimal: _Plain(lambda value: Decimal(_text(value)), "text", "string"),
    datetime: _Plain(_time, "text", "string"),
    timedelta: _Plain(lambda value: timedelta(seconds=_number(value)), "number", "number"),
}


@functools.cache
def _held(hint: object) -> _Holds:
    if isinstance(hint, TypeAliasType | NewType):
        return _held(hint.__value__ if isinstance(hint, TypeAliasType) else hint.__supertype__)
    if hint in _PLAIN:
        return _PLAIN[hint]
    if isinstance(hint, type) and issubclass(hint, IntEnum):
        return _Plain(lambda value: hint(_whole_number(value)), "whole number", "number")
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        return _Records((hint,))
    return _held_by_arguments(hint)


def _held_by_arguments(hint: object) -> _Holds:
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Literal:
        return _Words(args)
    if origin is tuple and args[1:] == (...,):
        return _List(_held(args[0]))
    if origin in (Union, types.UnionType):
        one = _one_of([_held(arg) for arg in args if arg is not types.NoneType])
        return _OrNone(one) if types.NoneType in args else one
    raise TypeError(f"no record can hold a {hint}")


def _one_of(each: Sequence[_Holds]) -> _Holds:
    if all(one == each[0] for one in each):
        return each[0]
    records = [one.records for one in each if isinstance(one, _Records)]
    if len(records) == len(each):
        return _Records(tuple(chain.from_iterable(records)))
    words = [one.words for one in each if isinstance(one, _Words)]
    if len(words) == len(each):
        return _Words(tuple(chain.from_iterable(words)))
    raise TypeError(f"no record can hold any one of {each}")


def _records_in(hint: object) -> tuple[type, ...]:
    holds = _held(hint)
    assert isinstance(holds, _Records), f"{hint} is neither a record nor one of several"
    return holds.records


@functools.cache
def _fields(record: type) -> Mapping[str, tuple[_Holds, bool]]:
    hints = typing.get_type_hints(record)
    fields = dataclasses.fields(record)
    assert all(field.name != "kind" for field in fields), f"{record.__name__} has a field where its kind is written"
    return {field.name: (_held(hints[field.name]), field.default is not dataclasses.MISSING) for field in fields}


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
            return {"kind": kind_of(record)} | {name: getattr(value, name) for name in _fields(record)}
        case _:
            assert_never(value)


def _parsed[One](text: str | bytes, one_of: TypeForm[One], *, read_as: _As) -> One:
    try:
        return _record(_records_in(one_of), json.loads(text), read_as=read_as)
    except ArithmeticError as wrong:
        raise ValueError(str(wrong)) from wrong


def _read(holds: _Holds, value: object, *, read_as: _As) -> object:
    match holds:
        case _Plain(read):
            return read(value)
        case _Words(words):
            if value not in words:
                raise ValueError(f"{value!r} is none of {', '.join(words)}")
            return value
        case _List(each):
            if isinstance(value, list):
                return tuple(_read(each, one, read_as=read_as) for one in value)
            raise ValueError(f"{value!r} isn't a list")
        case _OrNone(one):
            return None if value is None else _read(one, value, read_as=read_as)
        case _Records(records):
            return _record(records, value, read_as=read_as)


def _record[One](records: tuple[type[One], ...], value: object, *, read_as: _As) -> One:
    given = dict(value) if isinstance(value, dict) else {}
    if read_as == "others":
        (record,) = records
        return record(**_held_by(record, _named_our_way(given), read_as=read_as))
    kind = given.pop("kind", None)
    for record in records:
        if kind_of(record) == kind:
            return record(**_held_by(record, given, read_as=read_as))
    raise ValueError(f"{kind!r} is none of {', '.join(map(kind_of, records))}")


def _held_by(record: type, given: Mapping[str, object], *, read_as: _As) -> dict[str, object]:
    fields = _fields(record)
    if read_as == "said" and given.keys() != fields.keys():
        raise ValueError(f"{kind_of(record)} doesn't have the fields {', '.join(given)}")
    if read_as == "others":
        given = {name: None for name, (holds, _) in fields.items() if isinstance(holds, _OrNone)} | dict(given)
    if missing := [name for name, (_, has_default) in fields.items() if name not in given and not has_default]:
        raise ValueError(f"{kind_of(record)} has no {', '.join(missing)}")
    return {name: _read(holds, given[name], read_as=read_as) for name, (holds, _) in fields.items() if name in given}


def _named_our_way(given: Mapping[str, object]) -> Mapping[str, object]:
    return {re.sub(r"(?<=[a-z\d])(?=[A-Z])", "_", name).lower(): value for name, value in given.items()}


class _Printed:
    def __init__(self, printed_in: Mapping[str, Sequence[object]]) -> None:
        self._printed_in = printed_in
        self.taken: dict[str, set[str]] = {file: set() for file in printed_in}
        self.types: dict[str, str] = {}
        self.read: dict[str, dict[str, object]] = {}
        self.names = False
        self._named: dict[str, object] = {}

    def type_of(self, hint: object) -> str:
        if isinstance(hint, TypeAliasType | NewType) and self._is_taken(hint):
            return hint.__name__
        if isinstance(hint, TypeAliasType):
            if self._is_new(hint.__name__, hint):
                self.types[hint.__name__] = f"export type {hint.__name__} = {self.type_of(hint.__value__)};\n"
            return hint.__name__
        if isinstance(hint, NewType):
            if self._is_new(hint.__name__, hint):
                named = f"Named<{self.type_of(hint.__supertype__)}, {_literal(hint.__name__)}>"
                self.types[hint.__name__] = f"export type {hint.__name__} = {named};\n"
                self.names = True
            return hint.__name__
        if typing.get_origin(hint) in (Union, types.UnionType):
            return " | ".join("null" if arg is types.NoneType else self.type_of(arg) for arg in typing.get_args(hint))
        return self._unnamed_type_of(hint)

    def _is_taken(self, named: TypeAliasType | NewType) -> bool:
        file = next((file for file, elsewhere in self._printed_in.items() if named in elsewhere), None)
        if file is not None:
            self.taken[file].add(named.__name__)
        return file is not None

    def _unnamed_type_of(self, hint: object) -> str:
        match _held(hint):
            case _Plain(typescript=plain):
                return plain
            case _Words(words):
                return " | ".join(map(_literal, words))
            case _List():
                each = self.type_of(typing.get_args(hint)[0])
                return f"readonly ({each})[]" if " " in each else f"readonly {each}[]"
            case _Records((record,)):
                if self._is_new(record.__name__, record):
                    self.types[record.__name__] = self._interface(record)
                return record.__name__
            case _Records() | _OrNone():
                raise TypeError(f"{hint} has no name of its own")

    def _interface(self, record: type) -> str:
        hints = typing.get_type_hints(record)
        fields = "".join(f"  readonly {name}: {self.type_of(hints[name])};\n" for name in _fields(record))
        kind = f"  readonly kind: {_literal(kind_of(record))};\n"
        return f"export interface {record.__name__} {{\n{kind}{fields}}}\n"

    def _is_new(self, name: str, named: object) -> bool:
        if name in self._named:
            assert self._named[name] is named, f"two types are named {name}"
            return False
        self._named[name] = named
        self.types[name] = ""
        return True

    def constant(self, value: object) -> str:
        if isinstance(value, Mapping):
            fields = "".join(f"{_literal(key)}: {self.constant(each)},\n" for key, each in value.items())
            return f"{{\n{textwrap.indent(fields, '  ')}}}"
        if not isinstance(value, type | TypeAliasType | types.UnionType) and typing.get_origin(value) is not Union:
            return _literal(value)
        return f"oneOf<{self.type_of(value)}>(records, {_literal(self._kinds_read(_records_in(value)))})"

    def _kinds_read(self, records: tuple[type, ...]) -> list[str]:
        for record in records:
            kind = kind_of(record)
            if kind not in self.read:
                self.read[kind] = {}
                self.read[kind] |= {name: self._as_read(held) for name, (held, _) in _fields(record).items()}
        return [kind_of(record) for record in records]

    def _as_read(self, holds: _Holds) -> object:
        match holds:
            case _Plain(named=named):
                return named
            case _Words(words):
                return {"words": words}
            case _List(each):
                return {"list": self._as_read(each)}
            case _OrNone(one):
                return {"orNone": self._as_read(one)}
            case _Records(records):
                return {"records": self._kinds_read(records)}


def _literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)
