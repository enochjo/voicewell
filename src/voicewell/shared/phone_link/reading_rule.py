"""The one reading rule both halves of the Phone link read every message and every answer to an ask by, and how each
is written."""

import dataclasses
import json
import re
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Any, TypeAliasType

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


def kinds_of(messages: TypeAliasType | type) -> list[type]:
    """Each kind of message in `messages`, one dataclass or a type alias of one or a union of them and of such aliases,
    in the order defined."""
    if not isinstance(messages, TypeAliasType):
        return [messages]
    return [
        kind for member in typing.get_args(messages.__value__) or (messages.__value__,) for kind in kinds_of(member)
    ]


def kind_of(named: type) -> str:
    """The kind that names `named`, a message or an answer to an ask."""
    (kind,) = typing.get_args(typing.get_type_hints(named)["kind"])
    return str(kind)


@dataclass(frozen=True)
class FieldType:
    """One type a field of a message or an answer may have besides its kind, read alike at both ends of the Phone link."""

    # Its name in the browser half.
    name: str
    # The browser half's type of a value of it.
    typescript_type: str
    # Whether `value`, as read, is of this type.
    holds: Callable[[object], bool]
    # The same check, as the browser half makes it of a value named `field`.
    holds_in_typescript: str
    # The field's value, from JSON as read once it holds.
    read: Callable[[Any], object]


def _whole(value: object) -> bool:
    return isinstance(value, float) and value.is_integer()


# The types of one value or a list of them, by the Python type a field is defined with. A whole number is any number with
# no fraction, however it was written, as a browser can't tell them apart.
_FLAT_TYPES: dict[object, FieldType] = {
    str: FieldType("string", "string", lambda value: isinstance(value, str), 'typeof field === "string"', str),
    str | None: FieldType(
        "string or none",
        "string | null",
        lambda value: value is None or isinstance(value, str),
        'field === null || typeof field === "string"',
        lambda value: value,
    ),
    float: FieldType("number", "number", lambda value: isinstance(value, float), 'typeof field === "number"', float),
    int: FieldType("whole number", "number", _whole, "Number.isInteger(field)", int),
    bool: FieldType("yes or no", "boolean", lambda value: isinstance(value, bool), 'typeof field === "boolean"', bool),
    tuple[str, ...]: FieldType(
        "strings",
        "readonly string[]",
        lambda value: isinstance(value, list) and all(isinstance(one, str) for one in value),
        'Array.isArray(field) && field.every((one) => typeof one === "string")',
        tuple,
    ),
    tuple[int, ...]: FieldType(
        "whole numbers",
        "readonly number[]",
        lambda value: isinstance(value, list) and all(_whole(one) for one in value),
        "Array.isArray(field) && field.every(Number.isInteger)",
        lambda value: tuple(int(one) for one in value),
    ),
}


def _spaced(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", " ", name).lower()


def _choice(choice: TypeAliasType) -> FieldType:
    """A field holding one of the words the type alias `choice` names."""
    words: tuple[str, ...] = typing.get_args(choice.__value__)
    return FieldType(
        _spaced(choice.__name__),
        " | ".join(json.dumps(word) for word in words),
        lambda value: value in words,
        " || ".join(f"field === {json.dumps(word)}" for word in words),
        str,
    )


def _record(record: type) -> FieldType:
    """A field holding one `record`, a dataclass: an object with exactly its fields, each of its type."""
    types = field_types(record)
    shape = "; ".join(f"readonly {name}: {field_type.typescript_type}" for name, field_type in types.items())
    checks = ", ".join(f"{name}: {json.dumps(field_type.name)}" for name, field_type in types.items())
    return FieldType(
        _spaced(record.__name__),
        f"{{ {shape} }}",
        lambda value: isinstance(value, dict) and _holds_exactly(value, types),
        f"holdsRecord(field, {{ {checks} }})",
        lambda value: record(**{name: field_type.read(value[name]) for name, field_type in types.items()}),
    )


def _records(record: type) -> FieldType:
    """A field holding any number of `record`s, each as _record holds one."""
    one = _record(record)
    return FieldType(
        f"{one.name}s",
        f"readonly {one.typescript_type}[]",
        lambda value: isinstance(value, list) and all(one.holds(each) for each in value),
        f"Array.isArray(field) && field.every((one) => {one.holds_in_typescript.replace('(field,', '(one,')})",
        lambda value: tuple(one.read(each) for each in value),
    )


@cache
def field_type(defined_as: Any) -> FieldType:
    """The type of a field defined with the Python type `defined_as`: a flat one above, a choice of words, a dataclass or
    a tuple of any number of one."""
    if defined_as in _FLAT_TYPES:
        return _FLAT_TYPES[defined_as]
    if isinstance(defined_as, TypeAliasType):
        return _choice(defined_as)
    if typing.get_origin(defined_as) is tuple:
        return _records(typing.get_args(defined_as)[0])
    assert dataclasses.is_dataclass(defined_as), f"the Phone link reads no field of type {defined_as}"
    return _record(typing.cast(type, defined_as))


@cache
def field_types(named: type) -> Mapping[str, FieldType]:
    """The type of each field of `named`, a message, an answer or a record, by its name, but for the kind naming it."""
    hints = typing.get_type_hints(named)
    return {field.name: field_type(hints[field.name]) for field in dataclasses.fields(named) if field.name != "kind"}


def _holds_exactly(fields: Mapping[str, object], types: Mapping[str, FieldType]) -> bool:
    return fields.keys() == types.keys() and all(types[name].holds(value) for name, value in fields.items())


def _no_json_constant(constant: str) -> object:
    raise ValueError(f"{constant} is no JSON")


def read_exactly(text: str, messages: TypeAliasType | type) -> object | None:
    """The one of `messages` that `text`, as received, is exactly: its kind and every other field it defines, each of
    its type, and no other field. None when `text` is none of them."""
    try:
        # A browser reads every JSON number as one kind of number, so this end does too.
        body = json.loads(text, parse_int=float, parse_constant=_no_json_constant)
    except (ValueError, RecursionError):
        # Nested deeper than Python reads is no message either, as it is none to a browser.
        return None
    if not isinstance(body, dict):
        return None
    named = body.pop("kind", None)
    for kind in kinds_of(messages):
        types = field_types(kind)
        if named == kind_of(kind) and _holds_exactly(body, types):
            read: object = kind(**{name: types[name].read(value) for name, value in body.items()})
            return read
    return None


def as_sent(message: "DataclassInstance") -> dict[str, object]:
    """`message`, any message or answer to an ask, as it is sent. Reading it back gives the same message."""
    return dataclasses.asdict(message)
