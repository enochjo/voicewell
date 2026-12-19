"""The Phone link's browser half: everything the Phone page needs from the Phone link, written from its one definition
there, so the Phone page holds none of the Phone link's rules and only calls them."""

import dataclasses
import inspect
import json
import typing
from typing import Any, TypeAliasType

from voicewell.phone_link.asks import (
    BUY_OFFER_HEADER,
    GOOGLE_ID_TOKEN_HEADER,
    GROUP_HEADER,
    GROUP_NAME_HEADER,
    INVITE_HEADER,
    MARK_HEADER,
    NOT_LET_IN_STATUS,
    PHONE_PAGE_ASKS,
    SESSION_ADDRESS_HEADER,
    SIGN_IN_HEADER,
    PhonePageAsk,
)
from voicewell.phone_link.audio_frame import AudioFrame
from voicewell.phone_link.closes import DROPPED, Close
from voicewell.phone_link.what_shows import bubbles_shown
from voicewell.phone_link.messages import (
    READING_LANGUAGE_DEVICE_TAGS,
    TARGET_LANGUAGES,
    Bubble,
    BubbleEnded,
    FromPhone,
    FromPhoneOnText,
    TimingCheckAnswered,
    ToPhone,
    ToRecorder,
)
from voicewell.phone_link.paths_and_arrivals import TEXT_CONNECTION_PATH, Arrival
from voicewell.phone_link.phone_recorder import PhoneRecorder
from voicewell.phone_link.reading_rule import FIELD_TYPES, FieldType, kind_of, kinds_of

__all__ = ["browser_half"]


def browser_half() -> str:
    """The browser half as TypeScript: a type and a reader for every message and every answer to a Phone page ask, and
    every rule a Phone page follows. The same definitions always give the same text."""
    parts = [_reading_rule()]
    parts.extend(_sent_to_a_phone(ToPhone, "text connection"))
    parts.extend(_sent_to_a_phone(ToRecorder, "audio connection"))
    from_phone = kinds_of(FromPhone)
    parts.extend(_message_type(message) for message in from_phone)
    parts.append(
        "/** Every message a Phone sends as text on its audio connection. */\n"
        f"export type FromPhone = {' | '.join(message.__name__ for message in from_phone)};\n"
    )
    from_phone_on_text = kinds_of(FromPhoneOnText)
    parts.extend(_message_type(message) for message in from_phone_on_text)
    parts.append(
        "/** Every message a Phone sends on its text connection. */\n"
        f"export type FromPhoneOnText = {' | '.join(message.__name__ for message in from_phone_on_text)};\n"
    )
    languages = "".join(
        f"  {code}: {json.dumps(name, ensure_ascii=False)},\n" for code, name in TARGET_LANGUAGES.items()
    )
    parts.append(
        "/** Every Target language a Phone may choose, by its code, with its name in its own script. */\n"
        f"export const targetLanguages = {{\n{languages}}} as const;\n"
    )
    tags = "".join(f"  {code}: {json.dumps(tag)},\n" for code, tag in READING_LANGUAGE_DEVICE_TAGS.items())
    parts.append(
        "/** The BCP 47 language subtag a browser gives a device set to each Target language, by its code. */\n"
        f"export const targetLanguageDeviceTags = {{\n{tags}}} as const;\n"
    )
    parts.append(_audio_frame())
    parts.append(_phone_recorder())
    parts.append(_bubbles_shown())
    parts.append(_arrival())
    codes = "".join(f"  {close.name}: {close.value},\n" for close in Close)
    parts.append(
        f"{_doc_comment(Close)}const closeCodes = {{\n{codes}}} as const;\n\n"
        "/** The name of a close the Session app makes. */\nexport type Close = keyof typeof closeCodes;\n\n"
        "/** How a Phone connection closed: as a close the Session app makes, by its name, or DROPPED for any other. */\n"
        f"export type ClosedAs = Close | {json.dumps(DROPPED)};\n\n"
        "/**\n"
        " * How a Phone connection that closed with `code` closed: the name of the Session app's close with that code, or\n"
        " * DROPPED for any close the Session app doesn't make, such as a network drop or a connection that never opened.\n"
        " * The page never sees the number.\n"
        " */\n"
        "export function closedAs(code: number): ClosedAs {\n"
        "  const named = Object.entries(closeCodes).find(([, closeCode]) => closeCode === code);\n"
        f"  return named === undefined ? {json.dumps(DROPPED)} : (named[0] as Close);\n"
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
    parts.append(
        "/** The header a signed-in Phone carries its sign-in mark in, starting a session or asking whether it is signed in. */\n"
        f"export const signInHeader = {json.dumps(SIGN_IN_HEADER)};\n"
        "\n"
        "/** The header signing in carries the ID token Google's sign-in button gave the Phone in. */\n"
        f"export const googleIdTokenHeader = {json.dumps(GOOGLE_ID_TOKEN_HEADER)};\n"
        "\n"
        "/** The header starting a session carries the permanent id of the Group it is for in. */\n"
        f"export const groupHeader = {json.dumps(GROUP_HEADER)};\n"
        "\n"
        "/** The header making a Group carries its name in, percent-encoded as UTF-8, as encodeURIComponent writes it. */\n"
        f"export const groupNameHeader = {json.dumps(GROUP_NAME_HEADER)};\n"
        "\n"
        "/** The header tapping Buy carries the amount tapped in, in US cents. */\n"
        f"export const buyOfferHeader = {json.dumps(BUY_OFFER_HEADER)};\n"
        "\
"
        "/** The headers becoming a Member carries the Session address of the session the Phone is in, and its invite, in. */\n"
        f"export const sessionAddressHeader = {json.dumps(SESSION_ADDRESS_HEADER)};\n"
        f"export const inviteHeader = {json.dumps(INVITE_HEADER)};\n"
        "\n"
        "/** The header a Phone asking how its start is going carries its mark in. */\n"
        f"export const markHeader = {json.dumps(MARK_HEADER)};\n"
        "\n"
        "/** The status the Front desk answers a Phone page ask it doesn't let in with. */\n"
        f"export const notLetInStatus = {NOT_LET_IN_STATUS};\n"
    )
    answers_written: set[str] = set()
    for ask in PHONE_PAGE_ASKS:
        # Asks that share their answers, such as signing in and out, share one type and one reader of them.
        if ask.answers.__name__ not in answers_written:
            answers_written.add(ask.answers.__name__)
            parts.append(_phone_page_answers(ask))
        parts.append(_phone_page_ask(ask))
    return "\n".join(parts)


def _reading_rule() -> str:
    """The Phone link's one reading rule, which every reader in the browser half reads by."""
    field_types = " | ".join(json.dumps(field_type.name) for field_type in FIELD_TYPES.values())
    holds = "".join(
        f"  {json.dumps(field_type.name)}: (field) => {field_type.holds_in_typescript},\n"
        for field_type in FIELD_TYPES.values()
    )
    return (
        "/** The type of a field of a message or an answer besides its kind, as the Phone link reads it. */\n"
        f"export type FieldType = {field_types};\n\n"
        "// Whether `field`, JSON as read, is of each FieldType.\n"
        f"const holds: {{ readonly [Type in FieldType]: (field: unknown) => boolean }} = {{\n{holds}}};\n\n"
        + _READ_NAMED
    )


# The one check of every arriving message and answer, which the Phone link's Python half makes by the same rule.
_READ_NAMED = """\
// `text`, as received, as the named shape its kind gives, when it is JSON of an object with exactly that kind's
// `fields`, each of its FieldType.
function readNamed<Named extends { readonly kind: string }>(
  text: string,
  fields: { readonly [Kind in Named["kind"]]: Readonly<Record<string, FieldType>> },
): Named | undefined {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return undefined;
  }
  if (
    typeof value !== "object" ||
    value === null ||
    !("kind" in value) ||
    typeof value.kind !== "string" ||
    !Object.hasOwn(fields, value.kind)
  ) {
    return undefined;
  }
  const expected: Readonly<Record<string, FieldType>> = fields[value.kind as Named["kind"]];
  const arrived = Object.entries(value).filter(([name]) => name !== "kind");
  const matches =
    arrived.length === Object.keys(expected).length &&
    arrived.every(([name, field]) => {
      const type = Object.hasOwn(expected, name) ? expected[name] : undefined;
      return type !== undefined && holds[type](field);
    });
  return matches ? (value as Named) : undefined;
}

// Whether `record`, JSON as read, is an object with exactly `fields`, each of its FieldType.
function holdsRecord(record: unknown, fields: Readonly<Record<string, FieldType>>): boolean {
  if (typeof record !== "object" || record === null || Array.isArray(record)) {
    return false;
  }
  const arrived = Object.entries(record);
  return (
    arrived.length === Object.keys(fields).length &&
    arrived.every(([name, field]) => {
      const type = Object.hasOwn(fields, name) ? fields[name] : undefined;
      return type !== undefined && holds[type](field);
    })
  );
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
        " * field for field, and the Phone connection refuses it.\n"
        " */\n"
        f"export function read{union.__name__}(text: string): {union.__name__} | undefined {{\n"
        f"  return readNamed<{union.__name__}>(text, {fields_name});\n"
        "}\n"
    )
    return parts


def _phone_page_answers(ask: PhonePageAsk[Any]) -> str:
    answers = kinds_of(ask.answers)
    parts = [_message_type(answer) for answer in answers]
    union = ask.answers.__name__
    fields = f"{union[0].lower()}{union[1:]}Fields"
    checked_fields = "".join(f"  {kind_of(answer)}: {_field_checks(answer)},\n" for answer in answers)
    parts.append(
        f"/** Every answer to a Phone page ask answered with a {union}. */\n"
        f"export type {union} = {' | '.join(answer.__name__ for answer in answers)};\n"
    )
    parts.append(f"// The fields of each {union}, by its kind.\nconst {fields} = {{\n{checked_fields}}} as const;\n")
    parts.append(
        "/**\n"
        f" * `answer`, the text the Front desk answered a Phone page ask with, as the {union} it is, or undefined when it\n"
        " * is none of the ask's answers, field for field.\n"
        " */\n"
        f"export function read{union}(answer: string): {union} | undefined {{\n"
        f"  return readNamed<{union}>(answer, {fields});\n"
        "}\n"
    )
    return "\n".join(parts)


def _phone_page_ask(ask: PhonePageAsk[Any]) -> str:
    union = ask.answers.__name__
    return (
        f"/** The Phone page ask {ask.name}, answered with a {union}. */\n"
        f"export const {_camel(ask.name)} = {{\n"
        f"  method: {json.dumps(ask.method)},\n  path: {json.dumps(ask.path)},\n"
        f"  answers: {union[0].lower()}{union[1:]}Fields,\n}} as const satisfies PhonePageAsk<{union}>;\n"
    )


def _audio_frame() -> str:
    number, sample = AudioFrame.NUMBER, AudioFrame.SAMPLE
    assert (number.format, sample.format) == ("<I", "<h"), "the browser half writes another frame layout"
    return (
        f"/**\n{_comment_lines(AudioFrame)} *\n"
        " * Made from `samples` as the mic heard them, each from -1 to 1 of its full scale, and returned as the one\n"
        " * binary message a Phone sends it as.\n */\n"
        "export function audioFrame(firstSample: number, samples: Float32Array): ArrayBuffer {\n"
        f"  const frame = new DataView(new ArrayBuffer({number.size} + samples.length * {sample.size}));\n"
        "  frame.setUint32(0, firstSample, true);\n"
        "  samples.forEach((sample, index) => {\n"
        f"    const whole = Math.max({AudioFrame.LEAST}, Math.min(Math.round(sample * {AudioFrame.FULL_SCALE}), "
        f"{AudioFrame.MOST}));\n"
        f"    frame.setInt16({number.size} + index * {sample.size}, whole, true);\n"
        "  });\n"
        "  return frame.buffer;\n"
        "}\n"
    )


def _phone_recorder() -> str:
    """A Phone recorder's duties, the same as in the Phone link, giving what each gives as named fields."""
    (field,) = dataclasses.fields(PhoneRecorder)
    next_sample = _camel(field.name)
    first, tapped = PhoneRecorder.tap_to_record(0, 0.0)
    first_sample = first.next_sample
    assert PhoneRecorder(first_sample).heard(3) == (PhoneRecorder(first_sample + 3), first_sample), (
        "the browser half numbers stretches another way"
    )
    tap, heard, answer = PhoneRecorder.tap_to_record, PhoneRecorder.heard, PhoneRecorder.answer_timing_check
    return (
        f"{_doc_comment(PhoneRecorder)}export interface PhoneRecorder {{\n  readonly {next_sample}: number;\n}}\n\n"
        f"{_doc_comment(tap)}export function {_camel(tap.__name__)}(\n  rate: number,\n  at: number,\n"
        "): { readonly recorder: PhoneRecorder; readonly message: TappedToRecord } {\n"
        f"  return {{ recorder: {{ {next_sample}: {first_sample} }}, message: "
        f"{{ kind: {json.dumps(kind_of(type(tapped)))}, rate, at }} }};\n}}\n\n"
        f"{_doc_comment(heard)}export function {_camel(heard.__name__)}(\n  recorder: PhoneRecorder,\n"
        "  count: number,\n): { readonly recorder: PhoneRecorder; readonly firstSample: number } {\n"
        f"  return {{ recorder: {{ {next_sample}: recorder.{next_sample} + count }}, "
        f"firstSample: recorder.{next_sample} }};\n}}\n\n"
        f"{_doc_comment(answer)}export function {_camel(answer.__name__)}(check: TimingCheck, at: number): "
        "TimingCheckAnswered {\n"
        f"  return {{ kind: {json.dumps(kind_of(TimingCheckAnswered))}, number: check.number, at }};\n}}\n"
    )


def _bubbles_shown() -> str:
    """What a Phone shows from the Bubbles it is sent, the same as in the Phone link."""

    def words(text: str) -> tuple[str, ...]:
        return tuple(text.split())

    first = Bubble(0, 0, (), words("good"), (), False, False)
    other = Bubble(1, 2, words("네"), (), words("yes"), False, False)
    again = Bubble(0, 1, words("좋은 아침"), (), words("good morning"), True, False)
    assert bubbles_shown([first, other, again]) == (again, other), "the browser half replaces Bubbles another way"
    assert bubbles_shown([first, other, again, BubbleEnded(0)]) == (other,), "the browser half ends Bubbles another way"
    bubble, ended = Bubble.__name__, BubbleEnded.__name__
    # A Map keeps each id where it was first set, as the Phone link's dict does.
    return (
        f"{_doc_comment(bubbles_shown)}export function {_camel(bubbles_shown.__name__)}(\n"
        f"  received: readonly ({bubble} | {ended})[],\n): readonly {bubble}[] {{\n"
        f"  const shown = new Map<number, {bubble}>();\n"
        "  for (const bubble of received) {\n"
        "    switch (bubble.kind) {\n"
        f"      case {json.dumps(kind_of(Bubble))}:\n"
        "        shown.set(bubble.id, bubble);\n"
        "        break;\n"
        f"      case {json.dumps(kind_of(BubbleEnded))}:\n"
        "        shown.delete(bubble.id);\n"
        "        break;\n"
        "    }\n"
        "  }\n"
        "  return [...shown.values()];\n"
        "}\n"
    )


def _camel(name: str) -> str:
    first, *rest = name.split("_")
    return first + "".join(word.title() for word in rest)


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
    fields = "".join(
        f"  readonly {name}: {field_type.typescript_type};\n" for name, field_type in _other_fields(message).items()
    )
    return (
        f"{_doc_comment(message)}export interface {message.__name__} {{\n"
        f"  readonly kind: {json.dumps(kind_of(message))};\n{fields}}}\n"
    )


def _field_checks(message: type) -> str:
    fields = _other_fields(message)
    if not fields:
        return "{}"
    return "{ " + ", ".join(f"{name}: {json.dumps(field_type.name)}" for name, field_type in fields.items()) + " }"


def _other_fields(message: type) -> dict[str, FieldType]:
    hints = typing.get_type_hints(message)
    fields = {}
    for field in dataclasses.fields(message):
        if field.name == "kind":
            continue
        assert hints[field.name] in FIELD_TYPES, f"{message.__name__}.{field.name} has no type the Phone link reads"
        fields[field.name] = FIELD_TYPES[hints[field.name]]
    return fields


def _doc_comment(definition: object) -> str:
    lines = inspect.cleandoc(getattr(definition, "__doc__", None) or "").splitlines()
    if len(lines) == 1:
        return f"/** {lines[0]} */\n"
    return f"/**\n{_comment_lines(definition)} */\n"


def _comment_lines(definition: object) -> str:
    lines = inspect.cleandoc(getattr(definition, "__doc__", None) or "").splitlines()
    return "".join(f" * {line}\n" if line else " *\n" for line in lines)
