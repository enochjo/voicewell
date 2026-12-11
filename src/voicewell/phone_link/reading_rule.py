"""The one reading rule both halves of the Phone link read every message and every answer to an ask by, and how each
is written (ADR 111)."""

import dataclasses
import json
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeAliasType

from voicewell.phone_link.messages import ShownWord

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
    """One type a field of a message or an answer may have besides its kind, as both halves of the Phone link read it
    from JSON, which has one kind of number; no field is true or false (ADR 111)."""

    # Its name in the browser half.
    name: str
    # The browser half's type of a value of it.
    typescript_type: str
    # Whether `value`, JSON as read, every number read as JSON's one kind of number, is of this type.
    holds: Callable[[object], bool]
    # The same check, as the browser half makes it of a value named `field`.
    holds_in_typescript: str
    # The field's value, from JSON as read once it holds.
    read: Callable[[Any], object]


def _shown_word(value: object) -> bool:
    """Whether `value`, JSON as read, is a ShownWord: exactly its text and one of its kinds."""
    return (
        isinstance(value, dict)
        and sorted(value) == ["kind", "text"]
        and isinstance(value["text"], str)
        and value["kind"] in SHOWN_WORD_KINDS
    )


# Every kind a ShownWord may be.
SHOWN_WORD_KINDS: tuple[str, ...] = typing.get_args(typing.get_type_hints(ShownWord)["kind"])


def _whole(value: object) -> bool:
    return isinstance(value, float) and value.is_integer()


# The one reading rule's types, by the Python type a field is defined with. Both halves read every message and answer
# by it: an object with exactly its kind's fields, each of its type here. A whole number is a number with no fraction,
# however it was written; whole numbers are a list of them, in order; shown words are a list of ShownWords, each an
# object with exactly its text and its kind.
FIELD_TYPES: Mapping[object, FieldType] = {
    tuple[ShownWord, ...]: FieldType(
        "shown words",
        "readonly ShownWord[]",
        lambda value: isinstance(value, list) and all(_shown_word(one) for one in value),
        "Array.isArray(field) && field.every(isShownWord)",
        lambda value: tuple(ShownWord(**one) for one in value),
    ),
    str: FieldType("string", "string", lambda value: isinstance(value, str), 'typeof field === "string"', str),
    float: FieldType("number", "number", lambda value: isinstance(value, float), 'typeof field === "number"', float),
    int: FieldType("whole number", "number", _whole, "Number.isInteger(field)", int),
    tuple[int, ...]: FieldType(
        "whole numbers",
        "readonly number[]",
        lambda value: isinstance(value, list) and all(_whole(one) for one in value),
        "Array.isArray(field) && field.every(Number.isInteger)",
        lambda value: tuple(int(one) for one in value),
    ),
}


def _no_json_constant(constant: str) -> object:
    raise ValueError(f"{constant} is no JSON")


def read_exactly(text: str, messages: TypeAliasType | type) -> object | None:
    """The one of `messages` that `text`, as received, is exactly, by the one reading rule both halves read by: JSON of
    an object with its kind and every other field it defines, each of the type FIELD_TYPES gives, and no other field.
    None when `text` isn't JSON or is none of them."""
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
    """`message`, any message or answer to an ask, as it is sent: one JSON object, its fields by name, `kind` among
    them, which `read_exactly` reads back as the same message."""
    return dataclasses.asdict(message)
