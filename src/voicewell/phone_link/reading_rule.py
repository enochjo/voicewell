"""The one reading rule both halves of the Phone link read every message and every answer to an ask by, and how each
is written."""

import dataclasses
import json
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeAliasType

from voicewell.phone_link.messages import SessionChange
from voicewell.phone_link.receipt import Receipt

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
    """One type a field of a message or an answer may have besides its kind, read alike at both ends of the Phone link.
    No field is true or false."""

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


# Every change a Phone may make to the session's languages.
SESSION_CHANGES: tuple[str, ...] = typing.get_args(SessionChange.__value__)


def _whole(value: object) -> bool:
    return isinstance(value, float) and value.is_integer()


# The one reading rule's types, by the Python type a field is defined with, but for records, below. A whole number is any number with no
# fraction, however it was written, as a browser can't tell them apart.
_FLAT_TYPES: dict[object, FieldType] = {
    str: FieldType("string", "string", lambda value: isinstance(value, str), 'typeof field === "string"', str),
    str | None: FieldType(
        "string or none",
        "string | null",
        lambda value: value is None or isinstance(value, str),
        'field === null || typeof field === "string"',
        lambda value: value,
    ),
    SessionChange: FieldType(
        "session change",
        " | ".join(json.dumps(change) for change in SESSION_CHANGES),
        lambda value: value in SESSION_CHANGES,
        " || ".join(f"field === {json.dumps(change)}" for change in SESSION_CHANGES),
        str,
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


def _record(record: type) -> FieldType:
    """A field holding one `record`, a dataclass whose every field is of a flat type above: an object with exactly those
    fields, each of its type."""
    hints = typing.get_type_hints(record)
    types = {field.name: _FLAT_TYPES[hints[field.name]] for field in dataclasses.fields(record)}

    def holds(value: object) -> bool:
        return (
            isinstance(value, dict)
            and sorted(value) == sorted(types)
            and all(field_type.holds(value[name]) for name, field_type in types.items())
        )

    shape = "; ".join(f"readonly {name}: {field_type.typescript_type}" for name, field_type in types.items())
    checks = ", ".join(f"{name}: {json.dumps(field_type.name)}" for name, field_type in types.items())
    return FieldType(
        record.__name__.lower(),
        f"{{ {shape} }}",
        holds,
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


FIELD_TYPES: Mapping[object, FieldType] = {
    **_FLAT_TYPES,
    Receipt: _record(Receipt),
    tuple[Receipt, ...]: _records(Receipt),
}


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
    for kind in kinds_of(messages):
        types = typing.get_type_hints(kind)
        fields = [name for name in types if name != "kind"]
        if (
            isinstance(body, dict)
            and body.get("kind") == kind_of(kind)
            and sorted(body) == sorted(types)
            and all(FIELD_TYPES[types[name]].holds(body[name]) for name in fields)
        ):
            read: object = kind(**{name: FIELD_TYPES[types[name]].read(body[name]) for name in fields})
            return read
    return None


def as_sent(message: "DataclassInstance") -> dict[str, object]:
    """`message`, any message or answer to an ask, as it is sent. Reading it back gives the same message."""
    return dataclasses.asdict(message)
