// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates (ADR 40).

/** Tells a Phone that its session is ready. */
export interface SessionReady {
  readonly kind: "session_ready";
}

/** Every message the Session app sends a Phone. */
export type ToPhone = SessionReady;

/** The JSON type a field of a message arrives as. */
export type FieldType = "string" | "number" | "boolean";

/**
 * Each message the Session app sends a Phone, by its kind: the JSON type of each of its other fields.
 * A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
export const toPhoneFields = {
  session_ready: {},
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

/** What a Phone arrives at the session with: its Host pass. */
export interface Arrival {
  readonly host_pass: string;
}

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
