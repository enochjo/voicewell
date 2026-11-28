// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates (ADR 40).

/**
 * Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
 * other Phone that arrives with it in as a Guest's Phone while the session runs.
 */
export interface HostsPhone {
  readonly kind: "hosts_phone";
  readonly invite: string;
}

/** Tells a Phone that its session is ready and it is a Guest's Phone. */
export interface GuestsPhone {
  readonly kind: "guests_phone";
}

/** Every message the Session app sends a Phone. */
export type ToPhone = HostsPhone | GuestsPhone;

/** The JSON type a field of a message arrives as. */
export type FieldType = "string" | "number" | "boolean";

/**
 * Each message the Session app sends a Phone, by its kind: the JSON type of each of its other fields.
 * A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
export const toPhoneFields = {
  hosts_phone: { invite: "string" },
  guests_phone: {},
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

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
