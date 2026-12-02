"""The Phone link's browser half: the Phone page's message types, the address each Phone connection opens at, the
readers that check each arriving message, how a stretch of the mic's audio is sent, and the name of each close (ADR
40); and, for every Phone page ask, where it is asked, the type of each answer and the reader that checks an arriving
answer (ADR 69). All are written from their one definition in the Phone link, so the Phone page's pure piece holds
none of the Phone link's rules and deals only in typed messages.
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
    kinds_of,
)

__all__ = ["browser_half"]

_JSON_TYPES: dict[object, str] = {str: "string", int: "number", float: "number", bool: "boolean"}


def browser_half() -> str:
    """The browser half as TypeScript. It holds, for every message the Session app sends a Phone on its text
    connection and on its audio connection, a type and a reader that refuses any arrival that isn't one, field for
    field; each thing a Phone may arrive with, the path it gives, and the address of a Phone connection; the name of
    every close, and how a Phone connection names a close by its code; every message a Phone sends as text on its
    audio connection, and how it writes each stretch of the mic's audio there; and, for every Phone page ask, a type
    for each of its answers, where it is asked, the JSON type of each answer's fields besides its kind, and the reader
    of an arriving answer (ADR 69). The same definitions always give the same text.
    """
    field_types = " | ".join(json.dumps(json_type) for json_type in dict.fromkeys(_JSON_TYPES.values()))
    parts = [f"/** The JSON type a field of a message arrives as. */\nexport type FieldType = {field_types};\n"]
    parts.append(_READ_NAMED)
    parts.extend(_sent_to_a_phone(ToPhone, "text connection"))
    parts.extend(_sent_to_a_phone(ToRecorder, "audio connection"))
    from_phone = kinds_of(FromPhone)
    parts.extend(_message_type(message) for message in from_phone)
    parts.append(
        "/** Every message a Phone sends as text on its audio connection. */\n"
        f"export type FromPhone = {' | '.join(message.__name__ for message in from_phone)};\n"
    )
    parts.append(_audio_frame())
    parts.append(_arrival())
    codes = "".join(f"  {close.name}: {close.value},\n" for close in Close)
    parts.append(
        f"{_doc_comment(Close)}const closeCodes = {{\n{codes}}} as const;\n\n"
        "/** The name of a close the Session app makes. */\nexport type Close = keyof typeof closeCodes;\n\n"
        "/** How a Phone connection closed: as a close the Session app makes, by its name, or DROPPED for any other. */\n"
        'export type ClosedAs = Close | "DROPPED";\n\n'
        "/**\n"
        " * How a Phone connection that closed with `code` closed: the name of the Session app's close with that code, or\n"
        " * DROPPED for any close the Session app doesn't make, such as a network drop or a connection that never opened.\n"
        " * The page never sees the number.\n"
        " */\n"
        "export function closedAs(code: number): ClosedAs {\n"
        "  const named = Object.entries(closeCodes).find(([, closeCode]) => closeCode === code);\n"
        '  return named === undefined ? "DROPPED" : (named[0] as Close);\n'
        "}\n"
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


# The one check of every arriving message and answer: exactly its kind's fields, each of its JSON type.
_READ_NAMED = """\
// `value` as the named shape its kind gives, when it has exactly that kind's `fields`, each of its JSON type.
function readNamed<Named extends { readonly kind: string }>(
  value: unknown,
  fields: { readonly [Kind in Named["kind"]]: Readonly<Record<string, FieldType>> },
): Named | undefined {
  if (typeof value !== "object" || value === null || !("kind" in value) || !Object.hasOwn(fields, String(value.kind))) {
    return undefined;
  }
  const expected: Readonly<Record<string, FieldType>> = fields[value.kind as Named["kind"]];
  const arrived = Object.entries(value).filter(([name]) => name !== "kind");
  const matches =
    arrived.length === Object.keys(expected).length &&
    arrived.every(([name, field]) => Object.hasOwn(expected, name) && typeof field === expected[name]);
  return matches ? (value as Named) : undefined;
}
"""


def _sent_to_a_phone(union: TypeAliasType, connection: str) -> list[str]:
    """For every message in `union`, which the Session app sends a Phone on its `connection`: a type for each, one for
    the union, the JSON type of each message's fields besides its kind, by its kind, and the reader of an arrival."""
    fields_name = union.__name__[0].lower() + union.__name__[1:] + "Fields"
    messages = kinds_of(union)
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
        f"const {fields_name} = {{\n{checked_fields}}} as const satisfies {{\n"
        f'  readonly [Kind in {union.__name__}["kind"]]: Readonly<Record<string, FieldType>>;\n'
        "};\n"
    )
    parts.append(
        "/**\n"
        f" * The message that arrived as `text` on a Phone's {connection}, or undefined when it is no {union.__name__},\n"
        " * field for field, and the Phone connection refuses it. Text that isn't JSON is never sent, so it throws.\n"
        " */\n"
        f"export function read{union.__name__}(text: string): {union.__name__} | undefined {{\n"
        f"  return readNamed<{union.__name__}>(JSON.parse(text), {fields_name});\n"
        "}\n"
    )
    return parts


def _phone_page_ask(ask: PhonePageAsk[Any]) -> str:
    answers = kinds_of(ask.answers)
    parts = [_message_type(answer) for answer in answers]
    union = ask.answers.__name__
    parts.append(
        f"/** Every answer to the Phone page ask {ask.name}. */\n"
        f"export type {union} = {' | '.join(answer.__name__ for answer in answers)};\n"
    )
    checked_fields = "".join(f"    {kind_of(answer)}: {_field_checks(answer)},\n" for answer in answers)
    first, *rest = ask.name.split("_")
    name = first + "".join(word.title() for word in rest)
    parts.append(
        f"/** The Phone page ask {ask.name}, answered with a {union}. */\n"
        f"export const {name} = {{\n"
        f"  method: {json.dumps(ask.method)},\n  path: {json.dumps(ask.path)},\n"
        f"  answers: {{\n{checked_fields}  }},\n}} as const satisfies PhonePageAsk<{union}>;\n"
    )
    parts.append(
        "/**\n"
        f" * `answer`, the JSON the Front desk answered {name} with, as the {union} it is, or undefined when it is none\n"
        " * of the ask's answers, field for field.\n"
        " */\n"
        f"export function read{union}(answer: unknown): {union} | undefined {{\n"
        f"  return readNamed<{union}>(answer, {name}.answers);\n"
        "}\n"
    )
    return "\n".join(parts)


def _audio_frame() -> str:
    assert (_FRAME_NUMBER.format, _FRAME_SAMPLE.format) == ("<I", "<h"), "the browser half writes another frame layout"
    lines = inspect.cleandoc(AudioFrame.__doc__ or "").splitlines()
    doc = "".join(f" * {line}\n" if line else " *\n" for line in lines)
    return (
        f"/**\n{doc} *\n"
        " * Made from `samples` as the mic heard them, each from -1 to 1 of its full scale, and returned as the one\n"
        " * binary message a Phone sends it as.\n */\n"
        "export function audioFrame(firstSample: number, samples: Float32Array): ArrayBuffer {\n"
        f"  const frame = new DataView(new ArrayBuffer({_FRAME_NUMBER.size} + samples.length * {_FRAME_SAMPLE.size}));\n"
        "  frame.setUint32(0, firstSample, true);\n"
        "  samples.forEach((sample, index) => {\n"
        "    // A sample at the mic's full scale, 1, is 32768, one past the largest a sample can be sent as; the browser\n"
        "    // can hand on samples past full scale, which a whole number would otherwise wrap round into a loud click.\n"
        "    const whole = Math.max(-32768, Math.min(Math.round(sample * 32768), 32767));\n"
        f"    frame.setInt16({_FRAME_NUMBER.size} + index * {_FRAME_SAMPLE.size}, whole, true);\n"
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
    parts.append(
        "/** The address of the Phone connection at `path` under the Session address `sessionAddress`. */\n"
        "export function connectionAddress(sessionAddress: string, path: string): string {\n"
        "  const address = new URL(path, sessionAddress);\n"
        "  // A Phone connection is a WebSocket, secure when the Session address is.\n"
        '  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";\n'
        "  return address.toString();\n"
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
