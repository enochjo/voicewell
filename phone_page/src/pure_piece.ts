// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen.
import {
  type Arrival,
  arrivalPath,
  type FieldType,
  type SessionStart,
  startSession,
  type ToPhone,
  toPhoneFields,
} from "./phone_link";

/** What the page shows. */
export type Screen =
  // A way to start a session.
  | { readonly kind: "start" }
  // A session is starting, or the page is joining one from an Invite link, and it waits to be told it is ready.
  | { readonly kind: "starting" }
  // The session couldn't start: `why`, in words for the Host, and a way to start again.
  | { readonly kind: "start_failed"; readonly why: string }
  // The session is ready.
  | { readonly kind: "ready" };

/** Something that happened to the page. */
export type Happening =
  // The person tapped to start a session.
  | { readonly kind: "start_tapped" }
  // The Front desk answered the page's ask to start a session with `answer`, the JSON as it arrived.
  | { readonly kind: "front_desk_answered"; readonly answer: unknown }
  // The page's ask to start a session got no answer that is JSON, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // A message arrived on the page's Phone connection, as the text it came in.
  | { readonly kind: "message_arrived"; readonly text: string };

/** Something the page does. */
export type Effect =
  // Ask the Front desk to start a session, where the Phone link's startSession says; its answer comes back as
  // front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session" }
  // Open the Phone connection at `address`; each message on it comes back as message_arrived.
  | { readonly kind: "connect"; readonly address: string };

/** What the page shows next, and what it does, in this order. */
export interface Step {
  readonly screen: Screen;
  readonly effects: readonly Effect[];
}

/**
 * What the page shows and does when it opens at `pageAddress`, its whole address at the Front desk. Opened from an
 * Invite link, which carries the Session address and the session's invite, it joins that session as a Guest's Phone;
 * opened any other way, it offers to start a session.
 */
export function opened(pageAddress: string): Step {
  const carried = new URL(pageAddress).searchParams;
  const sessionAddress = carried.get("session_address");
  const invite = carried.get("invite");
  if (sessionAddress === null || invite === null) {
    return { screen: { kind: "start" }, effects: [] };
  }
  return {
    screen: { kind: "starting" },
    effects: [{ kind: "connect", address: phoneConnectionAddress(sessionAddress, { invite }) }],
  };
}

/**
 * What the page shows and does after `happening`, while it shows `screen`. The same inputs always give the same step.
 * A message that isn't one the Phone link defines, field for field, is refused: the page stays as it is. Text that
 * isn't JSON is never sent by the Session app, so it is a bug and throws. An answer from the Front desk that isn't one
 * the Phone link defines for its ask, field for field, is taken as the Front desk not being reached.
 */
export function next(screen: Screen, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped":
      return { screen: { kind: "starting" }, effects: [{ kind: "start_session" }] };
    case "front_desk_answered": {
      const answer = readNamed<SessionStart>(happening.answer, startSession.answers);
      return answer === undefined ? next(screen, { kind: "front_desk_unreached" }) : afterStarting(screen, answer);
    }
    case "front_desk_unreached":
      return { screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." }, effects: [] };
    case "message_arrived": {
      const message = readNamed<ToPhone>(JSON.parse(happening.text), toPhoneFields);
      if (message === undefined) {
        return { screen, effects: [] };
      }
      switch (message.kind) {
        // The Host's page shows nothing new with the invite yet; sharing the Invite link comes with the Host's
        // session screen. The audio connection's path is used once the Phone recorder records (#66).
        case "hosts_phone":
        case "guests_phone":
          return { screen: { kind: "ready" }, effects: [] };
      }
    }
  }
}

function afterStarting(screen: Screen, answer: SessionStart): Step {
  switch (answer.kind) {
    case "way_in":
      return {
        screen,
        effects: [
          { kind: "connect", address: phoneConnectionAddress(answer.session_address, { host_pass: answer.host_pass }) },
        ],
      };
    case "start_failed":
      return { screen: { kind: "start_failed", why: answer.why }, effects: [] };
  }
}

function phoneConnectionAddress(sessionAddress: string, arrival: Arrival): string {
  const address = new URL(arrivalPath(arrival), sessionAddress);
  // A Phone connection is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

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
