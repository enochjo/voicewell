// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen. The Phone link's browser half holds the rules of
// every connection, reading what arrives and writing what is sent, so this piece deals only in typed messages (ADR 40).
import {
  type Arrival,
  arrivalPath,
  type ClosedAs,
  connectionAddress,
  type FromPhone,
  type SessionStart,
  type ToPhone,
  type ToRecorder,
} from "./phone_link";

/** One of the page's Phone connections, by name: its text connection, "text", or its audio connection, "audio". */
export type Connection = "text" | "audio";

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
  // One of the page's Phone connections closed: `why`, in words for the person, and a way to start a session. It shows
  // the same as start_failed.
  | { readonly kind: "session_lost"; readonly why: string }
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
  // The Front desk answered the page's ask to start a session with `answer`.
  | { readonly kind: "front_desk_answered"; readonly answer: SessionStart }
  // The page's ask to start a session got no answer the page could read, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // `message` arrived on the page's text connection.
  | { readonly kind: "message_arrived"; readonly message: ToPhone }
  // The person tapped to record.
  | { readonly kind: "record_tapped" }
  // The mic and the audio connection opened, the mic recording at `rate` samples a second from when the page's own
  // clock read `at`, in seconds. The page's own clock is one that never goes back, read the same way every time.
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  // `message` arrived on the page's audio connection when the page's own clock read `at`.
  | { readonly kind: "recorder_message_arrived"; readonly message: ToRecorder; readonly at: number }
  // The mic or the audio connection couldn't be opened, such as when the person refused the mic.
  | { readonly kind: "recorder_failed" }
  // The mic heard `samples`, the next stretch since the last, one channel, each from -1 to 1 of its full scale.
  | { readonly kind: "mic_heard"; readonly samples: Float32Array }
  // The open Phone connection `connection` closed, as the Phone link names it, after an error too.
  | { readonly kind: "connection_closed"; readonly connection: Connection; readonly closed: ClosedAs };

/** Something the page does. */
export type Effect =
  // Ask the Front desk to start a session, where the Phone link's startSession says; its answer comes back as
  // front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session" }
  // Open the Phone connection `connection` at `address`; each message on it comes back as message_arrived, and its
  // close as connection_closed.
  | { readonly kind: "connect"; readonly connection: "text"; readonly address: string }
  // Ask the browser for the mic as `mic` says, and open the Phone connection `connection` at `address`; once both are
  // open it comes back as recorder_started, or as recorder_failed, with the mic let go, if either can't be opened; then
  // what the mic hears comes back as mic_heard, each message on the connection as recorder_message_arrived, and its
  // close as connection_closed.
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  // Send `message` as text on the Phone connection `connection`.
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: FromPhone }
  // Send one stretch of the Recording on the Phone connection `connection`, as the Phone link's audioFrame makes it.
  | {
      readonly kind: "send_audio";
      readonly connection: "audio";
      readonly firstSample: number;
      readonly samples: Float32Array;
    }
  // Let go of the Phone connection `connection` and, for the audio connection, the mic; nothing more comes back from it.
  | { readonly kind: "let_go"; readonly connection: Connection };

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
 * A happening that can't come on the screen shown, such as a tap to record before the session is ready, is a bug and
 * throws.
 */
export function next(screen: Screen, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped":
      return { screen: { kind: "starting" }, effects: [{ kind: "start_session" }] };
    case "front_desk_answered":
      return afterStarting(happening.answer);
    case "front_desk_unreached":
      return { screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." }, effects: [] };
    case "message_arrived":
      return afterTold(screen, happening.message);
    case "record_tapped":
      assertShowing(screen, "ready");
      return {
        screen: { kind: "record_starting", audioAddress: screen.audioAddress },
        effects: [{ kind: "record", connection: "audio", mic: rawMic, address: screen.audioAddress }],
      };
    case "recorder_started":
      if (screen.kind === "session_lost") {
        return { screen, effects: [{ kind: "let_go", connection: "audio" }] };
      }
      assertShowing(screen, "record_starting");
      return {
        screen: { kind: "recording", nextSample: 0 },
        effects: [
          {
            kind: "tell_session",
            connection: "audio",
            message: { kind: "tapped_to_record", rate: happening.rate, at: happening.at },
          },
        ],
      };
    case "recorder_message_arrived":
      assertShowing(screen, "recording");
      return afterRecorderTold(screen, happening.message, happening.at);
    case "recorder_failed":
      if (screen.kind === "session_lost") {
        return { screen, effects: [] };
      }
      assertShowing(screen, "record_starting");
      return { screen: { kind: "ready", audioAddress: screen.audioAddress }, effects: [] };
    case "mic_heard":
      assertShowing(screen, "recording");
      return {
        screen: { kind: "recording", nextSample: screen.nextSample + happening.samples.length },
        effects: [
          { kind: "send_audio", connection: "audio", firstSample: screen.nextSample, samples: happening.samples },
        ],
      };
    case "connection_closed":
      return afterClosed(screen, happening.connection, happening.closed);
  }
}

// The mic with the browser's own clean-up switched off (ADR 65), and no rate asked, so it records at the phone's own
// (ADR 67).
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

// What the person is told when a Phone connection closes as `closed` and the page can't go on in the session. Every
// close is named, so a new one fails the type check until it has its words (ADR 40).
const lostBecause: { readonly [Closed in ClosedAs]: string } = {
  NOT_LET_IN: "This link doesn't let you into the session.",
  DROPPED: "The connection to the session was lost. Please try again.",
};

// A Phone connection closed as `closed`. Either one closing ends the session for the page: it says why, and lets go of
// every connection it holds and the mic. A Recording started while it was let go is let go of as it starts. The text
// connection is open from joining on, and the audio connection only while recording.
function afterClosed(screen: Screen, connection: Connection, closed: ClosedAs): Step {
  const lost = { kind: "session_lost", why: lostBecause[closed] } as const;
  switch (screen.kind) {
    case "joining":
    case "ready":
    case "record_starting":
      if (connection === "audio") {
        throw new Error(`The page's audio connection closed while showing ${screen.kind}`);
      }
      return { screen: lost, effects: [{ kind: "let_go", connection: "text" }] };
    case "recording":
      return {
        screen: lost,
        effects: [
          { kind: "let_go", connection: "text" },
          { kind: "let_go", connection: "audio" },
        ],
      };
    case "start":
    case "starting":
    case "start_failed":
    case "session_lost":
      throw new Error(`The page's ${connection} connection closed while showing ${screen.kind}`);
  }
}

function afterTold(screen: Screen, message: ToPhone): Step {
  assertShowing(screen, "joining");
  switch (message.kind) {
    // The Host's page shows nothing new with the invite yet; sharing the Invite link comes with the Host's session
    // screen.
    case "hosts_phone":
    case "guests_phone":
      return {
        screen: { kind: "ready", audioAddress: connectionAddress(screen.sessionAddress, message.audio_path) },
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
        effects: [
          {
            kind: "tell_session",
            connection: "audio",
            message: { kind: "timing_check_answered", number: message.number, at },
          },
        ],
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
    effects: [
      { kind: "connect", connection: "text", address: connectionAddress(sessionAddress, arrivalPath(arrival)) },
    ],
  };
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
