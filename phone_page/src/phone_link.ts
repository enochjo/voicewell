// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates (ADR 40).

/** The JSON type a field of a message arrives as. */
export type FieldType = "string" | "number" | "boolean";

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

/** Every message a Phone is sent on its text connection. */
export type ToPhone = HostsPhone | GuestsPhone;

/**
 * Each message the Session app sends a Phone on its text connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
export const toPhoneFields = {
  hosts_phone: { invite: "string", audio_path: "string" },
  guests_phone: { audio_path: "string" },
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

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
export const toRecorderFields = {
  timing_check: { number: "number" },
} as const satisfies {
  readonly [Kind in ToRecorder["kind"]]: Readonly<Record<string, FieldType>>;
};

/**
 * Tells the session, as the first message on a Phone's audio connection, that the person tapped to record, and
 * the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 67). The Phone's Recording starts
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
 * -32768 to 32767, the mic's full scale being 32768, kept as 16-bit numbers in the machine's own byte order, so they
 * can be read straight from their bytes.
 * Returned as the one binary message a Phone sends it as.
 */
export function audioFrame(firstSample: number, samples: Int16Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(4 + samples.length * 2));
  frame.setUint32(0, firstSample, true);
  samples.forEach((sample, index) => {
    frame.setInt16(4 + index * 2, sample, true);
  });
  return frame.buffer;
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

/**
 * Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
 * the Session app closes with no other. Its value is the close's code, as a Phone receives it.
 */
export const closeCodes = {
  NOT_LET_IN: 4003,
} as const;

/** The name of a close the Session app makes. */
export type Close = keyof typeof closeCodes;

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
