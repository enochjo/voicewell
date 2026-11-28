"""The Phone link's browser half: the Phone page's message types, the data its Phone connection checks each arriving
message against, and the names of the closes, all written from their one definition in the Phone link (ADR 40).
"""

import dataclasses
import inspect
import json
import typing

from voicewell.phone_link import Close, ToPhone

__all__ = ["browser_half"]

_JSON_TYPES: dict[object, str] = {str: "string", int: "number", float: "number", bool: "boolean"}


def browser_half() -> str:
    """The browser half as TypeScript. It holds, for every message the Session app sends a Phone, a type and the JSON
    type of each field besides its kind, and the name and code of every close. The same definitions always give the
    same text.
    """
    messages = typing.get_args(ToPhone.__value__) or (ToPhone.__value__,)
    parts = [_message_type(message) for message in messages]
    parts.append(
        "/** Every message the Session app sends a Phone. */\n"
        f"export type ToPhone = {' | '.join(message.__name__ for message in messages)};\n"
    )
    field_types = " | ".join(json.dumps(json_type) for json_type in dict.fromkeys(_JSON_TYPES.values()))
    parts.append(f"/** The JSON type a field of a message arrives as. */\nexport type FieldType = {field_types};\n")
    checked_fields = "".join(f"  {_kind(message)}: {_field_checks(message)},\n" for message in messages)
    parts.append(
        "/**\n"
        " * Each message the Session app sends a Phone, by its kind: the JSON type of each of its other fields.\n"
        " * A Phone connection refuses an arriving message that doesn't match its kind's entry.\n"
        " */\n"
        f"export const toPhoneFields = {{\n{checked_fields}}} as const satisfies {{\n"
        '  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;\n'
        "};\n"
    )
    codes = "".join(f"  {close.name}: {close.value},\n" for close in Close)
    parts.append(
        f"{_doc_comment(Close)}export const closeCodes = {{\n{codes}}} as const;\n\n"
        "/** The name of a close the Session app makes. */\nexport type Close = keyof typeof closeCodes;\n"
    )
    return "\n".join(parts)


def _message_type(message: type) -> str:
    fields = "".join(f"  readonly {name}: {json_type};\n" for name, json_type in _other_fields(message).items())
    return (
        f"{_doc_comment(message)}export interface {message.__name__} {{\n"
        f"  readonly kind: {json.dumps(_kind(message))};\n{fields}}}\n"
    )


def _field_checks(message: type) -> str:
    fields = _other_fields(message)
    if not fields:
        return "{}"
    return "{ " + ", ".join(f"{name}: {json.dumps(json_type)}" for name, json_type in fields.items()) + " }"


def _kind(message: type) -> str:
    (kind,) = typing.get_args(typing.get_type_hints(message)["kind"])
    return str(kind)


def _other_fields(message: type) -> dict[str, str]:
    hints = typing.get_type_hints(message)
    fields = {}
    for field in dataclasses.fields(message):
        if field.name == "kind":
            continue
        assert hints[field.name] in _JSON_TYPES, f"{message.__name__}.{field.name} has no JSON type in the browser half"
        fields[field.name] = _JSON_TYPES[hints[field.name]]
    return fields


def _doc_comment(definition: type) -> str:
    lines = inspect.cleandoc(definition.__doc__ or "").splitlines()
    if len(lines) == 1:
        return f"/** {lines[0]} */\n"
    return "/**\n" + "".join(f" * {line}\n" for line in lines) + " */\n"
