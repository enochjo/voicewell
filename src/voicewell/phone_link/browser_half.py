"""The Phone link's browser half: the Phone page's message types, where its Phone connection opens, the data it checks
each arriving message against, and the names of the closes (ADR 40); and, for every Phone page ask, where it is asked,
the type of each answer and the data the page checks an arriving answer against (ADR 69). All are written from their
one definition in the Phone link.
"""

import dataclasses
import inspect
import json
import typing
from typing import Any, TypeAliasType

from voicewell.phone_link import (
    _FRAME_NUMBER,
    _FRAME_SAMPLE,
    PHONE_PAGE_ASKS,
    TEXT_CONNECTION_PATH,
    Arrival,
    AudioFrame,
    Close,
    FromPhone,
    PhonePageAsk,
    ToPhone,
    ToRecorder,
    kind_of,
)

__all__ = ["browser_half"]

_JSON_TYPES: dict[object, str] = {str: "string", int: "number", float: "number", bool: "boolean"}


def browser_half() -> str:
    """The browser half as TypeScript. It holds, for every message the Session app sends a Phone on its text
    connection and on its audio connection, a type and the JSON type of each field besides its kind; each thing a Phone
    may arrive with and the path it gives; the name and code of every close; every message a Phone sends as text on its
    audio connection, and how it writes each stretch of its audio there; and, for every Phone page ask, a type for each
    of its answers, where it is asked, and the JSON type of each answer's fields besides its kind (ADR 69). The same
    definitions always give the same text.
    """
    field_types = " | ".join(json.dumps(json_type) for json_type in dict.fromkeys(_JSON_TYPES.values()))
    parts = [f"/** The JSON type a field of a message arrives as. */\nexport type FieldType = {field_types};\n"]
    parts.extend(_sent_to_a_phone(ToPhone, "toPhoneFields", "text connection"))
    parts.extend(_sent_to_a_phone(ToRecorder, "toRecorderFields", "audio connection"))
    from_phone = typing.get_args(FromPhone.__value__) or (FromPhone.__value__,)
    parts.extend(_message_type(message) for message in from_phone)
    parts.append(
        "/** Every message a Phone sends as text on its audio connection. */\n"
        f"export type FromPhone = {' | '.join(message.__name__ for message in from_phone)};\n"
    )
    parts.append(_audio_frame())
    parts.append(_arrival())
    codes = "".join(f"  {close.name}: {close.value},\n" for close in Close)
    parts.append(
        f"{_doc_comment(Close)}export const closeCodes = {{\n{codes}}} as const;\n\n"
        "/** The name of a close the Session app makes. */\nexport type Close = keyof typeof closeCodes;\n"
    )
    parts.append(
        "/**\n"
        " * One Phone page ask: where on the Front desk it is asked, how, and each answer it may get, by its kind: the\n"
        " * JSON type of each of the answer's other fields. An arriving answer that doesn't match its kind's entry\n"
        " * isn't one of the ask's answers.\n"
        " */\n"
        'export interface PhonePageAsk<Answer extends { readonly kind: string }> {\n  readonly method: "POST";\n'
        "  readonly path: string;\n"
        '  readonly answers: { readonly [Kind in Answer["kind"]]: Readonly<Record<string, FieldType>> };\n'
        "}\n"
    )
    parts.extend(_phone_page_ask(ask) for ask in PHONE_PAGE_ASKS)
    return "\n".join(parts)


def _sent_to_a_phone(union: TypeAliasType, fields_name: str, connection: str) -> list[str]:
    """For every message in `union`, which the Session app sends a Phone on its `connection`: a type for each, one for
    the union, and the JSON type of each message's fields besides its kind, by its kind, as `fields_name`."""
    messages = typing.get_args(union.__value__) or (union.__value__,)
    parts = [_message_type(message) for message in messages]
    parts.append(
        f"/** Every message a Phone is sent on its {connection}. */\n"
        f"export type {union.__name__} = {' | '.join(message.__name__ for message in messages)};\n"
    )
    checked_fields = "".join(f"  {kind_of(message)}: {_field_checks(message)},\n" for message in messages)
    parts.append(
        "/**\n"
        f" * Each message the Session app sends a Phone on its {connection}, by its kind: the JSON type of each of its\n"
        " * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.\n"
        " */\n"
        f"export const {fields_name} = {{\n{checked_fields}}} as const satisfies {{\n"
        f'  readonly [Kind in {union.__name__}["kind"]]: Readonly<Record<string, FieldType>>;\n'
        "};\n"
    )
    return parts


def _phone_page_ask(ask: PhonePageAsk[Any]) -> str:
    answers = ask.kinds()
    parts = [_message_type(answer) for answer in answers]
    union = ask.answers.__name__
    parts.append(
        f"/** Every answer to the Phone page ask {ask.name}. */\n"
        f"export type {union} = {' | '.join(answer.__name__ for answer in answers)};\n"
    )
    checked_fields = "".join(f"    {kind_of(answer)}: {_field_checks(answer)},\n" for answer in answers)
    first, *rest = ask.name.split("_")
    parts.append(
        f"/** The Phone page ask {ask.name}, answered with a {union}. */\n"
        f"export const {first + ''.join(word.title() for word in rest)} = {{\n"
        f"  method: {json.dumps(ask.method)},\n  path: {json.dumps(ask.path)},\n"
        f"  answers: {{\n{checked_fields}  }},\n}} as const satisfies PhonePageAsk<{union}>;\n"
    )
    return "\n".join(parts)


def _audio_frame() -> str:
    assert (_FRAME_NUMBER.format, _FRAME_SAMPLE.format) == ("<I", "<h"), "the browser half writes another frame layout"
    lines = inspect.cleandoc(AudioFrame.__doc__ or "").splitlines()
    doc = "".join(f" * {line}\n" if line else " *\n" for line in lines)
    return (
        f"/**\n{doc} * Returned as the one binary message a Phone sends it as.\n */\n"
        "export function audioFrame(firstSample: number, samples: Int16Array): ArrayBuffer {\n"
        f"  const frame = new DataView(new ArrayBuffer({_FRAME_NUMBER.size} + samples.length * {_FRAME_SAMPLE.size}));\n"
        "  frame.setUint32(0, firstSample, true);\n"
        "  samples.forEach((sample, index) => {\n"
        f"    frame.setInt16({_FRAME_NUMBER.size} + index * {_FRAME_SAMPLE.size}, sample, true);\n"
        "  });\n"
        "  return frame.buffer;\n"
        "}\n"
    )


def _arrival() -> str:
    arrivals = typing.get_args(Arrival.__value__)
    parts = []
    for arrival in arrivals:
        hints = typing.get_type_hints(arrival)
        fields = ""
        for field in dataclasses.fields(arrival):
            assert hints[field.name] is str, (
                f"{arrival.__name__}.{field.name} isn't text, so it can't be sent in a connection's address"
            )
            fields += f"  readonly {field.name}: string;\n"
        parts.append(f"{_doc_comment(arrival)}export interface {arrival.__name__} {{\n{fields}}}\n")
    parts.append(
        "/** What a Phone arrives at the session with: its Host pass or the session's invite. */\n"
        f"export type Arrival = {' | '.join(arrival.__name__ for arrival in arrivals)};\n"
    )
    parts.append(
        "/** Where a Phone arriving with `arrival` opens its text connection, under the Session address. */\n"
        "export function arrivalPath(arrival: Arrival): string {\n"
        f"  return `{TEXT_CONNECTION_PATH}?${{new URLSearchParams(Object.entries(arrival))}}`;\n"
        "}\n"
    )
    return "\n".join(parts)


def _message_type(message: type) -> str:
    fields = "".join(f"  readonly {name}: {json_type};\n" for name, json_type in _other_fields(message).items())
    return (
        f"{_doc_comment(message)}export interface {message.__name__} {{\n"
        f"  readonly kind: {json.dumps(kind_of(message))};\n{fields}}}\n"
    )


def _field_checks(message: type) -> str:
    fields = _other_fields(message)
    if not fields:
        return "{}"
    return "{ " + ", ".join(f"{name}: {json.dumps(json_type)}" for name, json_type in fields.items()) + " }"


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
