// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen.
import {
  type Arrival,
  arrivalPath,
  type FieldType,
  type FromPhone,
  type SessionStart,
  startSession,
  type ToPhone,
  type ToRecorder,
  toPhoneFields,
  toRecorderFields,
} from "./phone_link";

/** What the page shows, with what it keeps to do next. */
export type Screen =
  // A way to start a session.
  | { readonly kind: "start" }
  // A session is starting, and the page waits for the Front desk's answer.
  | { readonly kind: "starting" }
  // The page has opened its Phone connection to the session at `sessionAddress` and waits to be told it is ready.
  // It shows the same as starting.
  | { readonly kind: "joining"; readonly sessionAddress: string }
  // The session couldn't start: `why`, in words for the Host, and a way to start again.
  | { readonly kind: "start_failed"; readonly why: string }
  // The session is ready, with a way to tap to record; the Phone's audio connection opens at `audioAddress`.
  | { readonly kind: "ready"; readonly audioAddress: string }
  // The person tapped to record, and the page waits for the mic and the audio connection to open.
  | { readonly kind: "record_starting"; readonly audioAddress: string }
  // The Phone records, and the next sample it sends is numbered `nextSample` within its Recording.
  | { readonly kind: "recording"; readonly nextSample: number };

/** Something that happened to the page. */
export type Happening =
  // The person tapped to start a session.
  | { readonly kind: "start_tapped" }
  // The Front desk answered the page's ask to start a session with `answer`, the JSON as it arrived.
  | { readonly kind: "front_desk_answered"; readonly answer: unknown }
  // The page's ask to start a session got no answer that is JSON, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // A message arrived on the page's Phone connection, as the text it came in.
  | { readonly kind: "message_arrived"; readonly text: string }
  // The person tapped to record.
  | { readonly kind: "record_tapped" }
  // The mic and the audio connection opened, the mic recording at `rate` samples a second from when the page's own
  // clock read `at`, in seconds. The page's own clock is one that never goes back, read the same way every time.
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  // A message arrived on the page's audio connection, as the text it came in, when the page's own clock read `at`.
  | { readonly kind: "recorder_message_arrived"; readonly text: string; readonly at: number }
  // The mic or the audio connection couldn't be opened, such as when the person refused the mic.
  | { readonly kind: "recorder_failed" }
  // The mic heard `samples`, the next stretch since the last, one channel, each from -1 to 1 of its full scale.
  | { readonly kind: "mic_heard"; readonly samples: Float32Array };

/** Something the page does. */
export type Effect =
  // Ask the Front desk to start a session, where the Phone link's startSession says; its answer comes back as
  // front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session" }
  // Open the Phone connection at `address`; each message on it comes back as message_arrived.
  | { readonly kind: "connect"; readonly address: string }
  // Ask the browser for the mic as `mic` says, and open the Phone's audio connection at `address`; once both are open
  // it comes back as recorder_started, or as recorder_failed, with the mic let go, if either can't be opened; then
  // what the mic hears comes back as mic_heard.
  | { readonly kind: "record"; readonly mic: MediaTrackConstraints; readonly address: string }
  // Send `message` as text on the audio connection.
  | { readonly kind: "tell_session"; readonly message: FromPhone }
  // Send one stretch of the Recording on the audio connection, as the Phone link's audioFrame makes it.
  | { readonly kind: "send_audio"; readonly firstSample: number; readonly samples: Int16Array };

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
  return join(sessionAddress, { invite });
}

/**
 * What the page shows and does after `happening`, while it shows `screen`. The same inputs always give the same step.
 * A message that isn't one the Phone link defines, field for field, is refused: the page stays as it is. Text that
 * isn't JSON is never sent by the Session app, so it is a bug and throws. An answer from the Front desk that isn't one
 * the Phone link defines for its ask, field for field, is taken as the Front desk not being reached. A happening that
 * can't come on the screen shown, such as a tap to record before the session is ready, is a bug and throws.
 */
export function next(screen: Screen, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped":
      return { screen: { kind: "starting" }, effects: [{ kind: "start_session" }] };
    case "front_desk_answered": {
      const answer = readNamed<SessionStart>(happening.answer, startSession.answers);
      return answer === undefined ? next(screen, { kind: "front_desk_unreached" }) : afterStarting(answer);
    }
    case "front_desk_unreached":
      return { screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." }, effects: [] };
    case "message_arrived": {
      const message = readNamed<ToPhone>(JSON.parse(happening.text), toPhoneFields);
      return message === undefined ? { screen, effects: [] } : afterTold(screen, message);
    }
    case "record_tapped":
      assertShowing(screen, "ready");
      return {
        screen: { kind: "record_starting", audioAddress: screen.audioAddress },
        effects: [{ kind: "record", mic: rawMic, address: screen.audioAddress }],
      };
    case "recorder_started":
      assertShowing(screen, "record_starting");
      return {
        screen: { kind: "recording", nextSample: 0 },
        effects: [
          { kind: "tell_session", message: { kind: "tapped_to_record", rate: happening.rate, at: happening.at } },
        ],
      };
    case "recorder_message_arrived": {
      assertShowing(screen, "recording");
      const message = readNamed<ToRecorder>(JSON.parse(happening.text), toRecorderFields);
      return message === undefined ? { screen, effects: [] } : afterRecorderTold(screen, message, happening.at);
    }
    case "recorder_failed":
      assertShowing(screen, "record_starting");
      return { screen: { kind: "ready", audioAddress: screen.audioAddress }, effects: [] };
    case "mic_heard":
      assertShowing(screen, "recording");
      return {
        screen: { kind: "recording", nextSample: screen.nextSample + happening.samples.length },
        effects: [
          {
            kind: "send_audio",
            firstSample: screen.nextSample,
            // A sample at the mic's full scale, 1, is 32768, one past the largest a sample can be sent as; the browser
            // can hand on samples past full scale, which a whole number would otherwise wrap round into a loud click.
            samples: Int16Array.from(happening.samples, (sample) =>
              Math.max(-32768, Math.min(Math.round(sample * 32768), 32767)),
            ),
          },
        ],
      };
  }
}

// The mic with the browser's own clean-up switched off (ADR 65), and no rate asked, so it records at the phone's own
// (ADR 67).
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

function afterTold(screen: Screen, message: ToPhone): Step {
  assertShowing(screen, "joining");
  switch (message.kind) {
    // The Host's page shows nothing new with the invite yet; sharing the Invite link comes with the Host's session
    // screen.
    case "hosts_phone":
    case "guests_phone":
      return {
        screen: { kind: "ready", audioAddress: sessionConnectionAddress(screen.sessionAddress, message.audio_path) },
        effects: [],
      };
  }
}

function afterRecorderTold(screen: Screen, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page (ADR 32).
    case "timing_check":
      return {
        screen,
        effects: [{ kind: "tell_session", message: { kind: "timing_check_answered", number: message.number, at } }],
      };
  }
}

function afterStarting(answer: SessionStart): Step {
  switch (answer.kind) {
    case "way_in":
      return join(answer.session_address, { host_pass: answer.host_pass });
    case "start_failed":
      return { screen: { kind: "start_failed", why: answer.why }, effects: [] };
  }
}

function join(sessionAddress: string, arrival: Arrival): Step {
  return {
    screen: { kind: "joining", sessionAddress },
    effects: [{ kind: "connect", address: sessionConnectionAddress(sessionAddress, arrivalPath(arrival)) }],
  };
}

function sessionConnectionAddress(sessionAddress: string, path: string): string {
  const address = new URL(path, sessionAddress);
  // A Phone connection is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

// What the page does on a happening holds only while it shows `kind`; on any other screen the happening is a bug.
function assertShowing<Kind extends Screen["kind"]>(
  screen: Screen,
  kind: Kind,
): asserts screen is Extract<Screen, { readonly kind: Kind }> {
  if (screen.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while showing ${screen.kind}`);
  }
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
