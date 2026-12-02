// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates (ADR 111).

/** The type of a field of a message or an answer besides its kind, as the Phone link reads it. */
export type FieldType = "string" | "number" | "whole number";

// Whether `field`, JSON as read, is of each FieldType.
const holds: { readonly [Type in FieldType]: (field: unknown) => boolean } = {
  "string": (field) => typeof field === "string",
  "number": (field) => typeof field === "number",
  "whole number": (field) => Number.isInteger(field),
};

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

/**
 * Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
 * other Phone that arrives with it in as a Guest's Phone while the session runs, and the path under the Session
 * address where this Phone alone opens its audio connection.
 */
export interface HostsPhone {
  readonly kind: "hosts_phone";
  readonly invite: string;
  readonly audio_path: string;
}

/**
 * Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
 * where this Phone alone opens its audio connection.
 */
export interface GuestsPhone {
  readonly kind: "guests_phone";
  readonly audio_path: string;
}

/**
 * Sends a Phone one Saved line to show: its `id`, which no other line of the session has; the Temporary voice
 * credited with it, numbered from 1; its `words`, each followed by one space but the last; and when it was said,
 * `said_at`, its first word's start on the session's clock, in seconds from the session's start. A line sent again
 * with the same id replaces the one shown.
 */
export interface LineSaved {
  readonly kind: "line_saved";
  readonly id: number;
  readonly voice: number;
  readonly words: string;
  readonly said_at: number;
}

/** Every message a Phone is sent on its text connection. */
export type ToPhone = HostsPhone | GuestsPhone | LineSaved;

/**
 * Each message the Session app sends a Phone on its text connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toPhoneFields = {
  hosts_phone: { invite: "string", audio_path: "string" },
  guests_phone: { audio_path: "string" },
  line_saved: { id: "whole number", voice: "whole number", words: "string", said_at: "number" },
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

/**
 * The message that arrived as `text` on a Phone's text connection, or undefined when it is no ToPhone,
 * field for field, and the Phone connection refuses it.
 */
export function readToPhone(text: string): ToPhone | undefined {
  return readNamed<ToPhone>(text, toPhoneFields);
}

/**
 * Asks a Phone, on its audio connection, the time on its own clock, to be answered at once with
 * TimingCheckAnswered carrying the same `number`.
 */
export interface TimingCheck {
  readonly kind: "timing_check";
  readonly number: number;
}

/** Every message a Phone is sent on its audio connection. */
export type ToRecorder = TimingCheck;

/**
 * Each message the Session app sends a Phone on its audio connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toRecorderFields = {
  timing_check: { number: "whole number" },
} as const satisfies {
  readonly [Kind in ToRecorder["kind"]]: Readonly<Record<string, FieldType>>;
};

/**
 * The message that arrived as `text` on a Phone's audio connection, or undefined when it is no ToRecorder,
 * field for field, and the Phone connection refuses it.
 */
export function readToRecorder(text: string): ToRecorder | undefined {
  return readNamed<ToRecorder>(text, toRecorderFields);
}

/**
 * Tells the session, as the first message on a Phone's audio connection, that the person tapped to record, and
 * the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 120). The Phone's Recording starts
 * here: its first sample is the first it heard after the tap, which it heard when its own clock read `at`.
 *
 * A Phone's own clock reads in seconds from any starting point it likes, the same one for every message it sends.
 */
export interface TappedToRecord {
  readonly kind: "tapped_to_record";
  readonly rate: number;
  readonly at: number;
}

/**
 * Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
 * when it answered, `at`, in seconds from the same starting point as its TappedToRecord's.
 */
export interface TimingCheckAnswered {
  readonly kind: "timing_check_answered";
  readonly number: number;
  readonly at: number;
}

/** Every message a Phone sends as text on its audio connection. */
export type FromPhone = TappedToRecord | TimingCheckAnswered;

/**
 * One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard.
 *
 * Its first sample's number counts its place within the Recording, counting from 0 at the tap, so the next stretch's
 * is this one's plus its length. Its `samples` are at the Recording's rate, one channel, each a whole number from
 * -32768 to 32767, the mic's full scale being 32768; a sample the mic hears past its full scale is sent as the nearer
 * of those two, never wrapped round. It is sent as one binary message: its first sample's number in 4 bytes, then
 * each sample in 2, every number little-endian, whatever the machine.
 *
 * Made from `samples` as the mic heard them, each from -1 to 1 of its full scale, and returned as the one
 * binary message a Phone sends it as.
 */
export function audioFrame(firstSample: number, samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(4 + samples.length * 2));
  frame.setUint32(0, firstSample, true);
  samples.forEach((sample, index) => {
    const whole = Math.max(-32768, Math.min(Math.round(sample * 32768), 32767));
    frame.setInt16(4 + index * 2, whole, true);
  });
  return frame.buffer;
}

/**
 * A Phone recorder held to its duties on its Phone's audio connection, stated once here for both halves of the
 * Phone link, so the Phone page's pure piece and the Stand-in Phone both follow them: the tap goes first, as
 * TappedToRecord, so a Phone recorder exists only once it is sent; then its samples are numbered from 0 at the tap and
 * run on without a gap, each stretch sent starting where the last one ended; and a timing check is answered at once
 * with its own number.
 *
 * Each duty gives what the Phone sends and, where its numbering moves on, the Phone recorder after it. The browser
 * half is generated from this definition.
 */
export interface PhoneRecorder {
  readonly nextSample: number;
}

/**
 * The person tapped to record, and the Phone's mic records at `rate` from when its own clock read `at`: its
 * Phone recorder, which numbers its first sample 0, and what the Phone sends first.
 */
export function tapToRecord(
  rate: number,
  at: number,
): { readonly recorder: PhoneRecorder; readonly message: TappedToRecord } {
  return { recorder: { nextSample: 0 }, message: { kind: "tapped_to_record", rate, at } };
}

/**
 * The mic heard `count` samples, the next stretch since the last: the Phone recorder after it, and the number
 * the stretch is sent with, on from the last.
 */
export function heard(
  recorder: PhoneRecorder,
  count: number,
): { readonly recorder: PhoneRecorder; readonly firstSample: number } {
  return { recorder: { nextSample: recorder.nextSample + count }, firstSample: recorder.nextSample };
}

/** The answer to `check`, sent as soon as it arrived, when the Phone's own clock read `at`. */
export function answerTimingCheck(check: TimingCheck, at: number): TimingCheckAnswered {
  return { kind: "timing_check_answered", number: check.number, at };
}

/**
 * The lines a Phone shows, from every line it was sent so far, `received`, in the order they arrived: each line
 * replacing any that arrived before it with its id, all in the order said, and lines said at the same moment in the
 * order of their ids. The Phone page's pure piece and the Stand-in Phone both show by it; the browser half is
 * generated from it.
 */
export function linesShown(received: readonly LineSaved[]): readonly LineSaved[] {
  const byId = new Map<number, LineSaved>();
  for (const line of received) {
    byId.set(line.id, line);
  }
  return [...byId.values()].sort((one, other) => one.said_at - other.said_at || one.id - other.id);
}

/** A Phone arriving at the session with its Host pass, to be let in as the Host's Phone. */
export interface ArrivalWithHostPass {
  readonly host_pass: string;
}

/** A Phone arriving at the session with the session's invite, to be let in as a Guest's Phone. */
export interface ArrivalWithInvite {
  readonly invite: string;
}

/** What a Phone arrives at the session with: its Host pass or the session's invite. */
export type Arrival = ArrivalWithHostPass | ArrivalWithInvite;

/** Where a Phone arriving with `arrival` opens its text connection, under the Session address. */
export function arrivalPath(arrival: Arrival): string {
  return `/phone?${new URLSearchParams(Object.entries(arrival))}`;
}

/** The address of the Phone connection at `path` under the Session address `sessionAddress`. */
export function connectionAddress(sessionAddress: string, path: string): string {
  const address = new URL(path, sessionAddress);
  // A Phone connection is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

/**
 * Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
 * the Session app closes with no other, but drops every connection when its session is lost (ADR 120). Its value is
 * the close's code, as a Phone receives it.
 */
const closeCodes = {
  NOT_LET_IN: 4003,
} as const;

/** The name of a close the Session app makes. */
export type Close = keyof typeof closeCodes;

/** How a Phone connection closed: as a close the Session app makes, by its name, or DROPPED for any other. */
export type ClosedAs = Close | "DROPPED";

/**
 * How a Phone connection that closed with `code` closed: the name of the Session app's close with that code, or
 * DROPPED for any close the Session app doesn't make, such as a network drop or a connection that never opened.
 * The page never sees the number.
 */
export function closedAs(code: number): ClosedAs {
  const named = Object.entries(closeCodes).find(([, closeCode]) => closeCode === code);
  return named === undefined ? "DROPPED" : (named[0] as Close);
}

/**
 * One Phone page ask: where on the Front desk it is asked, how, and each answer it may get, by its kind: the
 * JSON type of each of the answer's other fields. An arriving answer that doesn't match its kind's entry
 * isn't one of the ask's answers.
 */
export interface PhonePageAsk<Answer extends { readonly kind: string }> {
  readonly method: "POST";
  readonly path: string;
  readonly answers: { readonly [Kind in Answer["kind"]]: Readonly<Record<string, FieldType>> };
}

/**
 * What sends the Host's Phone into a session: where it connects, the Session address, and the Host pass it
 * arrives with.
 */
export interface WayIn {
  readonly kind: "way_in";
  readonly session_address: string;
  readonly host_pass: string;
}

/** That a session couldn't start, with `why` in words for the Host. No GPU was left running. */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** Every answer to the Phone page ask start_session. */
export type SessionStart = WayIn | StartFailed;

/** The Phone page ask start_session, answered with a SessionStart. */
export const startSession = {
  method: "POST",
  path: "/sessions",
  answers: {
    way_in: { session_address: "string", host_pass: "string" },
    start_failed: { why: "string" },
  },
} as const satisfies PhonePageAsk<SessionStart>;

/**
 * `answer`, the text the Front desk answered startSession with, as the SessionStart it is, or undefined when it is none
 * of the ask's answers, field for field.
 */
export function readSessionStart(answer: string): SessionStart | undefined {
  return readNamed<SessionStart>(answer, startSession.answers);
}
