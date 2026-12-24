"""How one of our records, a frozen dataclass, is written as JSON, read back, and typed in TypeScript. Every record is
written with its `kind`, its class's name in snake case, so any can be told from another: a renamed class or field is
another format. A field may be text, a number, yes or no, a Decimal, a time in UTC, a length of time, a Literal, a
record or one of several, a tuple of any number of one of these, or None."""

import dataclasses
import functools
import inspect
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
from typing import TYPE_CHECKING, Any, NewType, TypeAliasType, Union

if TYPE_CHECKING:
    from _typeshed import DataclassInstance
    from typing_extensions import TypeForm

__all__ = ["kind_of", "read_any_version", "read_exactly", "typescript", "written"]


def kind_of(record: type) -> str:
    """The kind `record`, a class of them, is written with, such as "bubble_gone" for BubbleGone."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", record.__name__).lower()


def written(record: "DataclassInstance") -> str:
    """`record` as JSON. A time is written to the millisecond, all a browser reads, and a length of time in seconds."""
    return json.dumps(record, default=_as_json, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read_exactly[One](text: str, one_of: "TypeForm[One]") -> One | None:
    """The record of a kind in `one_of` that `text`, from anyone at all, is exactly, with each of its fields and no other.
    None for anything else."""
    try:
        return typing.cast(One, _parsed(text, one_of, exactly=True))
    # Nested deeper than Python reads is no record either.
    except (ValueError, ArithmeticError, RecursionError):
        return None


def read_any_version[One](text: str, one_of: "TypeForm[One]") -> One:
    """The record of a kind in `one_of` that `text`, written by Voicewell, older or newer than this, holds: a field not known
    is ignored, and one missing takes its default. Raises ValueError for anything else."""
    try:
        return typing.cast(One, _parsed(text, one_of, exactly=False))
    except ArithmeticError as wrong:
        raise ValueError(str(wrong)) from wrong


def typescript(constants: Mapping[str, object], types: Sequence["TypeForm[Any]"] = ()) -> str:
    """TypeScript exporting each of `constants` by its name, and the type of every record they and `types` hold. A
    constant may hold types too: each is what the page's read.ts reads as one of them."""
    printed = _Printed()
    for hint in types:
        printed.type_of(hint)
    exported = [
        f"export const {name} = {printed.constant(value)}{' as const' if isinstance(value, Mapping) else ''};\n"
        for name, value in constants.items()
    ]
    parts = [*printed.types.values()]
    if printed.read:
        fields = "".join(f"  {kind}: {_literal(each)},\n" for kind, each in printed.read.items())
        parts.insert(0, 'import { oneOf, type Records } from "./read";\n')
        parts.append(f"// What the fields of each record read hold.\nconst records: Records = {{\n{fields}}};\n")
    return "\n".join([*parts, *exported])


# What a field may hold: one plain value, a word of a few, a record of a few, a list of any of these, or any or None.
type _Holds = _Plain | _Words | _Records | _List | _OrNone


@dataclass(frozen=True)
class _Plain:
    # The value read from JSON, failing with ValueError or ArithmeticError on any that isn't one.
    read: Callable[[object], object]
    # What read.ts calls it, and its type in TypeScript.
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
    if not isinstance(value, str):
        raise ValueError(f"{value!r} isn't text")
    # Half a character, as of an emoji cut in two, couldn't be sent on to any Phone.
    value.encode()
    return value


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"{value!r} isn't a number")
    return float(value)


def _whole_number(value: object) -> int:
    # However it was written, as a browser can't tell 1.0 from 1.
    if not _number(value).is_integer():
        raise ValueError(f"{value!r} isn't a whole number")
    return int(typing.cast(float, value))


def _yes_or_no(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{value!r} isn't yes or no")
    return value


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
def _held(hint: Any) -> _Holds:
    """What a field declared as `hint` holds."""
    if isinstance(hint, TypeAliasType):
        return _held(hint.__value__)
    if isinstance(hint, NewType):
        return _held(hint.__supertype__)
    if hint in _PLAIN:
        return _PLAIN[hint]
    if dataclasses.is_dataclass(hint):
        return _Records((typing.cast(type, hint),))
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Literal:
        return _Words(args)
    if origin is tuple and args[1:] == (...,):
        return _List(_held(args[0]))
    if origin in (Union, types.UnionType):
        if types.NoneType in args:
            return _OrNone(_held(Union[tuple(arg for arg in args if arg is not types.NoneType)]))
        each = [_held(arg) for arg in args]
        words = [word for one in each if isinstance(one, _Words) for word in one.words]
        records = [record for one in each if isinstance(one, _Records) for record in one.records]
        # Words and records together, or any other mix, couldn't be told apart.
        if not words and all(isinstance(one, _Records) for one in each):
            return _Records(tuple(records))
        if not records and all(isinstance(one, _Words) for one in each):
            return _Words(tuple(words))
    raise TypeError(f"no record can hold a {hint}")


@functools.cache
def _fields(record: type) -> Mapping[str, tuple[_Holds, bool]]:
    """What each field of `record` holds, by its name, and whether it has a default."""
    hints = typing.get_type_hints(record)
    fields = dataclasses.fields(record)
    assert all(field.name != "kind" for field in fields), f"{record.__name__} has a field where its kind is written"
    unset = dataclasses.MISSING
    return {
        field.name: (_held(hints[field.name]), field.default is not unset or field.default_factory is not unset)
        for field in fields
    }


def _as_json(value: object) -> object:
    """What JSON holds for a `value` it has no way of its own to write."""
    match value:
        case Decimal():
            return str(value)
        case datetime():
            assert value.tzinfo is not None, "a time is written with its time zone"
            return value.astimezone(UTC).isoformat(timespec="milliseconds")
        case timedelta():
            return value.total_seconds()
        case _:
            record = typing.cast("DataclassInstance", value)
            return {"kind": kind_of(type(record))} | {name: getattr(record, name) for name in _fields(type(record))}


def _parsed(text: str, one_of: object, *, exactly: bool) -> object:
    return _read(_held(one_of), json.loads(text), exactly)


def _read(holds: _Holds, value: object, exactly: bool) -> object:
    match holds:
        case _Plain(read):
            return read(value)
        case _Words(words):
            if value not in words:
                raise ValueError(f"{value!r} is none of {', '.join(words)}")
            return value
        case _List(each):
            if not isinstance(value, list):
                raise ValueError(f"{value!r} isn't a list")
            return tuple(_read(each, one, exactly) for one in value)
        case _OrNone(one):
            return None if value is None else _read(one, value, exactly)
        case _Records(records):
            given = dict(value) if isinstance(value, dict) else {}
            kind = given.pop("kind", None)
            for record in records:
                if kind_of(record) == kind:
                    return _record(record, given, exactly)
            raise ValueError(f"{kind!r} is none of {', '.join(map(kind_of, records))}")


def _record(record: type, given: dict[str, object], exactly: bool) -> object:
    fields = _fields(record)
    if exactly and given.keys() != fields.keys():
        raise ValueError(f"{kind_of(record)} doesn't have the fields {', '.join(given)}")
    if missing := [name for name, (_, has_default) in fields.items() if name not in given and not has_default]:
        raise ValueError(f"{kind_of(record)} has no {', '.join(missing)}")
    return record(**{name: _read(holds, given[name], exactly) for name, (holds, _) in fields.items() if name in given})


class _Printed:
    """The types printed so far, by their names, in the order met; and what each field of every record to be read holds, by
    the record's kind."""

    def __init__(self) -> None:
        self.types: dict[str, str] = {}
        self.read: dict[str, dict[str, object]] = {}
        # What each name is of, as two records of one name would be of one kind too.
        self._named: dict[str, object] = {}

    def type_of(self, hint: Any) -> str:
        """The TypeScript type of what is declared as `hint`, having printed each named one it leads to."""
        if isinstance(hint, TypeAliasType):
            if self._is_new(hint):
                self.types[hint.__name__] = f"export type {hint.__name__} = {self.type_of(hint.__value__)};\n"
            return hint.__name__
        if typing.get_origin(hint) in (Union, types.UnionType):
            return " | ".join(self.type_of(arg) for arg in typing.get_args(hint))
        if hint is types.NoneType:
            return "null"
        match _held(hint):
            case _Plain(typescript=plain):
                return plain
            case _Words(words):
                return " | ".join(map(_literal, words))
            case _List():
                each = self.type_of(typing.get_args(hint)[0])
                return f"readonly ({each})[]" if " " in each else f"readonly {each}[]"
            case _Records() | _OrNone():
                if self._is_new(hint):
                    self.types[hint.__name__] = self._interface(hint)
                return str(hint.__name__)

    def _interface(self, record: type) -> str:
        hints = typing.get_type_hints(record)
        fields = "".join(f"  readonly {name}: {self.type_of(hints[name])};\n" for name in _fields(record))
        kind = f"  readonly kind: {_literal(kind_of(record))};\n"
        return f"{_doc_comment(record)}export interface {record.__name__} {{\n{kind}{fields}}}\n"

    def _is_new(self, named: Any) -> bool:
        name = named.__name__
        if name in self._named:
            assert self._named[name] is named, f"two types are named {name}"
            return False
        self._named[name] = named
        # Its place is kept, as those it leads to are printed first.
        self.types[name] = ""
        return True

    def constant(self, value: object) -> str:
        """`value` in TypeScript, a type in it as what the page's reader takes for one of it."""
        if isinstance(value, Mapping):
            fields = "".join(f"{_literal(key)}: {self.constant(each)},\n" for key, each in value.items())
            return f"{{\n{textwrap.indent(fields, '  ')}}}"
        if not isinstance(value, type | TypeAliasType | types.UnionType) and typing.get_origin(value) is not Union:
            return _literal(value)
        holds = _held(value)
        assert isinstance(holds, _Records), f"{value} is neither a record nor one of several"
        return f"oneOf<{self.type_of(value)}>(records, {_literal(self._kinds_read(holds))})"

    def _kinds_read(self, holds: _Records) -> list[str]:
        """The kinds of the records it `holds`, having listed what the fields of each hold, and of each they lead to."""
        for record in holds.records:
            kind = kind_of(record)
            if kind not in self.read:
                self.read[kind] = {}
                self.read[kind] |= {name: self._as_read(held) for name, (held, _) in _fields(record).items()}
        return [kind_of(record) for record in holds.records]

    def _as_read(self, holds: _Holds) -> object:
        """What read.ts calls what a field `holds`."""
        match holds:
            case _Plain(named=named):
                return named
            case _Words(words):
                return {"words": words}
            case _List(each):
                return {"list": self._as_read(each)}
            case _OrNone(one):
                return {"orNone": self._as_read(one)}
            case _Records():
                return {"records": self._kinds_read(holds)}


def _literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _doc_comment(record: type) -> str:
    lines = inspect.cleandoc(record.__doc__ or "").splitlines()
    return "/**\n" + "".join(f" * {line}".rstrip() + "\n" for line in lines) + " */\n"
