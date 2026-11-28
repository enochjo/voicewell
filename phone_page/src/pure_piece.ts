// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen.
import { arrivalPath, type ToPhone, toPhoneFields } from "./phone_link";

/** What the page shows. */
export type Screen =
  // A way to start a session.
  | { readonly kind: "start" }
  // A session is starting, and the page waits to be told it is ready.
  | { readonly kind: "starting" }
  // The session couldn't start: `why`, in words for the Host, and a way to start again.
  | { readonly kind: "start_failed"; readonly why: string }
  // The session is ready.
  | { readonly kind: "ready" };

/** The Front desk's answer to starting a session, as its web interface promises it. */
export type FrontDeskAnswer =
  | { readonly session_address: string; readonly host_pass: string }
  | { readonly start_failed: string };

/** Something that happened to the page. */
export type Happening =
  // The person tapped to start a session.
  | { readonly kind: "start_tapped" }
  // The Front desk answered the page's ask to start a session.
  | { readonly kind: "front_desk_answered"; readonly answer: FrontDeskAnswer }
  // The page's ask to start a session got no answer it could read, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // A message arrived on the page's Phone connection, as the text it came in.
  | { readonly kind: "message_arrived"; readonly text: string };

/** Something the page does. */
export type Effect =
  // Ask the Front desk to start a session; its answer comes back as front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session" }
  // Open the Phone connection at `address`; each message on it comes back as message_arrived.
  | { readonly kind: "connect"; readonly address: string };

/** What the page shows next, and what it does, in this order. */
export interface Step {
  readonly screen: Screen;
  readonly effects: readonly Effect[];
}

/** What the page shows when it opens. */
export const firstScreen: Screen = { kind: "start" };

/**
 * What the page shows and does after `happening`, while it shows `screen`. The same inputs always give the same step.
 * A message that isn't one the Phone link defines, field for field, is refused: the page stays as it is. Text that
 * isn't JSON is never sent by the Session app, so it is a bug and throws.
 */
export function next(screen: Screen, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped":
      return { screen: { kind: "starting" }, effects: [{ kind: "start_session" }] };
    case "front_desk_answered": {
      const answer = happening.answer;
      if ("start_failed" in answer) {
        return { screen: { kind: "start_failed", why: answer.start_failed }, effects: [] };
      }
      return { screen, effects: [{ kind: "connect", address: phoneConnectionAddress(answer) }] };
    }
    case "front_desk_unreached":
      return { screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." }, effects: [] };
    case "message_arrived": {
      const message = readToPhone(happening.text);
      if (message === undefined) {
        return { screen, effects: [] };
      }
      switch (message.kind) {
        case "session_ready":
          return { screen: { kind: "ready" }, effects: [] };
      }
    }
  }
}

function phoneConnectionAddress(wayIn: { readonly session_address: string; readonly host_pass: string }): string {
  const address = new URL(arrivalPath({ host_pass: wayIn.host_pass }), wayIn.session_address);
  // A Phone connection is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

function readToPhone(text: string): ToPhone | undefined {
  const message: unknown = JSON.parse(text);
  if (
    typeof message !== "object" ||
    message === null ||
    !("kind" in message) ||
    !Object.hasOwn(toPhoneFields, String(message.kind))
  ) {
    return undefined;
  }
  const fields: Readonly<Record<string, string>> = toPhoneFields[message.kind as ToPhone["kind"]];
  const arrived = Object.entries(message).filter(([name]) => name !== "kind");
  const matches =
    arrived.length === Object.keys(fields).length && arrived.every(([name, value]) => typeof value === fields[name]);
  return matches ? (message as ToPhone) : undefined;
}
