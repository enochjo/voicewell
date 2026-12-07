// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen: what arrives comes here as it was received, and
// what is sent leaves here finished. The Phone link's browser half holds the rules of every connection, reading what
// arrives and writing what is sent, and this piece only calls them (ADR 111).
import {
  type Arrival,
  answerTimingCheck,
  arrivalPath,
  audioFrame,
  type Bubble,
  bubblesShown,
  type ClosedAs,
  connectionAddress,
  type FromPhone,
  heard,
  type LineShown,
  linesShown,
  notLetInStatus,
  ownerPassHeader,
  type PhoneRecorder,
  readSessionStart,
  readToPhone,
  readToRecorder,
  type SessionStart,
  type ToPhone,
  type ToRecorder,
  tapToRecord,
} from "./phone_link";

/** One of the page's Phone connections, by name: its text connection, "text", or its audio connection, "audio". */
export type Connection = "text" | "audio";

/**
 * What the page shows, with what it keeps to do next. In a session, the session's part, with the lines shown, is kept
 * apart from the recorder's part, so the lines stay shown whatever the recorder does.
 */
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
  // The page is in the session, where the Phone's audio connection opens at `audioAddress`. It shows `lines`, the
  // Saved lines and Live lines it was sent, as the Phone link shows them, and the `bubbles` it was sent, as the Phone
  // link shows them, beside its recorder's part, each voice by the Voice name last told it, in `names`. Each Saved line a
  // correction changed in the last 2 seconds is `highlighted`, and each Bubble it changed `highlightedBubbles`, by its
  // id, with the number of the last correction that changed it, of the `corrections` it was told of so far. It
  // `readsBubbles`, showing them instead of the lines, from its first Bubble on, even once every Bubble has ended.
  | {
      readonly kind: "in_session";
      readonly audioAddress: string;
      readonly lines: readonly LineShown[];
      readonly bubbles: readonly Bubble[];
      readonly readsBubbles: boolean;
      readonly names: ReadonlyMap<number, string>;
      readonly highlighted: ReadonlyMap<number, number>;
      readonly highlightedBubbles: ReadonlyMap<number, number>;
      readonly corrections: number;
      readonly recorder: RecorderPart;
    };

/** The recorder's part of the page in a session. */
export type RecorderPart =
  // The session is ready, with a way to tap to record.
  | { readonly kind: "ready" }
  // The person tapped to record, and the page waits for the mic and the audio connection to open.
  | { readonly kind: "record_starting" }
  // The Phone records, its Phone recorder held to its duties as the Phone link states them.
  | { readonly kind: "recording"; readonly recorder: PhoneRecorder };

/** Something that happened to the page. */
export type Happening =
  // The person tapped to start a session, on a page keeping `ownerPass`, the Owner pass, or null when it keeps none.
  | { readonly kind: "start_tapped"; readonly ownerPass: string | null }
  // The Front desk answered the page's ask to start a session with `status` and `text`, as received.
  | { readonly kind: "front_desk_answered"; readonly status: number; readonly text: string }
  // The page's ask to start a session got no answer, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // `text` arrived on the page's text connection, as received.
  | { readonly kind: "message_arrived"; readonly text: string }
  // The person tapped to record.
  | { readonly kind: "record_tapped" }
  // The mic and the audio connection opened, the mic recording at `rate` samples a second from when the page's own
  // clock read `at`, in seconds. The page's own clock is one that never goes back, read the same way every time.
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  // `text` arrived on the page's audio connection, as received, when the page's own clock read `at`.
  | { readonly kind: "recorder_message_arrived"; readonly text: string; readonly at: number }
  // The mic or the audio connection couldn't be opened, such as when the person refused the mic.
  | { readonly kind: "recorder_failed" }
  // The mic heard `samples`, the next stretch since the last, one channel, each from -1 to 1 of its full scale.
  | { readonly kind: "mic_heard"; readonly samples: Float32Array }
  // The open Phone connection `connection` closed, as the Phone link names it, after an error too.
  | { readonly kind: "connection_closed"; readonly connection: Connection; readonly closed: ClosedAs }
  // The highlight of the lines and Bubbles the correction numbered `correction` changed has shown for its time.
  | { readonly kind: "highlight_over"; readonly correction: number };

/** Something the page does. */
export type Effect =
  // Keep `ownerPass`, the Owner pass, in the browser's own storage, and show `address` in the address bar instead.
  | { readonly kind: "keep_owner_pass"; readonly ownerPass: string; readonly address: string }
  // Ask the Front desk to start a session, where the Phone link's startSession says, with `headers`; its answer comes
  // back as front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session"; readonly headers: Readonly<Record<string, string>> }
  // Open the Phone connection `connection` at `address`; each message on it comes back as message_arrived, and its
  // close as connection_closed.
  | { readonly kind: "connect"; readonly connection: "text"; readonly address: string }
  // Ask the browser for the mic as `mic` says, and open the Phone connection `connection` at `address`; once both are
  // open it comes back as recorder_started, or as recorder_failed, with the mic let go, if either can't be opened. From
  // then on the connection's close comes back as connection_closed, and the recorder is held, hearing nothing, until
  // it is kept or let go.
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  // Keep the recorder just started on the Phone connection `connection`: from now, what the mic hears comes back as
  // mic_heard, and each message on the connection as recorder_message_arrived.
  | { readonly kind: "keep_recording"; readonly connection: "audio" }
  // Send `message` as text on the Phone connection `connection`.
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: FromPhone }
  // Send `frame`, one stretch of the Recording as the Phone link's audioFrame makes it, as one binary message on the
  // Phone connection `connection`.
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer }
  // Let go of the Phone connection `connection` and, for the audio connection, the mic; nothing more comes back from it.
  | { readonly kind: "let_go"; readonly connection: Connection }
  // After `seconds`, come back as highlight_over for the correction numbered `correction`.
  | { readonly kind: "highlight_for"; readonly seconds: number; readonly correction: number };

/** What the page shows next, and what it does, in this order. */
export interface Step {
  readonly screen: Screen;
  readonly effects: readonly Effect[];
}

/**
 * What the page shows and does when it opens at `pageAddress`, its whole address at the Front desk. Opened from an
 * Invite link, which carries the Session address and the session's invite, it joins that session as a Guest's Phone;
 * opened any other way, it offers to start a session. Opened with the Owner pass after #, as `#owner=…`, which the
 * browser never sends on, it keeps the pass and takes it out of the address bar.
 */
export function opened(pageAddress: string): Step {
  const address = new URL(pageAddress);
  const ownerPass = new URLSearchParams(address.hash.slice(1)).get("owner");
  if (ownerPass !== null) {
    address.hash = "";
    return {
      screen: { kind: "start" },
      effects: [{ kind: "keep_owner_pass", ownerPass, address: address.toString() }],
    };
  }
  const sessionAddress = address.searchParams.get("session_address");
  const invite = address.searchParams.get("invite");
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
      return {
        screen: { kind: "starting" },
        effects: [
          {
            kind: "start_session",
            headers: happening.ownerPass === null ? {} : { [ownerPassHeader]: happening.ownerPass },
          },
        ],
      };
    case "front_desk_answered": {
      if (happening.status === notLetInStatus) {
        return notLetIn;
      }
      // An answer the page can't read, such as an error page from on the way, is taken as no answer.
      const answer = readSessionStart(happening.text);
      return answer === undefined ? unreached : afterStarting(answer);
    }
    case "front_desk_unreached":
      return unreached;
    case "message_arrived": {
      const message = readToPhone(happening.text);
      return message === undefined ? unchanged(screen) : afterTold(screen, message);
    }
    case "record_tapped":
      assertRecorder(screen, "ready");
      return {
        screen: { ...screen, recorder: { kind: "record_starting" } },
        effects: [{ kind: "record", connection: "audio", mic: rawMic, address: screen.audioAddress }],
      };
    case "recorder_started": {
      if (movedOnSinceItsSessionWasLost(screen)) {
        return { screen, effects: [{ kind: "let_go", connection: "audio" }] };
      }
      assertRecorder(screen, "record_starting");
      const { recorder, message } = tapToRecord(happening.rate, happening.at);
      return {
        screen: { ...screen, recorder: { kind: "recording", recorder } },
        effects: [
          { kind: "tell_session", connection: "audio", message },
          { kind: "keep_recording", connection: "audio" },
        ],
      };
    }
    case "recorder_message_arrived": {
      const message = readToRecorder(happening.text);
      if (message === undefined) {
        return unchanged(screen);
      }
      assertRecorder(screen, "recording");
      return afterRecorderTold(screen, message, happening.at);
    }
    case "recorder_failed":
      if (movedOnSinceItsSessionWasLost(screen)) {
        return unchanged(screen);
      }
      assertRecorder(screen, "record_starting");
      return { screen: { ...screen, recorder: { kind: "ready" } }, effects: [] };
    case "mic_heard": {
      assertRecorder(screen, "recording");
      const { recorder, firstSample } = heard(screen.recorder.recorder, happening.samples.length);
      return {
        screen: { ...screen, recorder: { kind: "recording", recorder } },
        effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(firstSample, happening.samples) }],
      };
    }
    case "connection_closed":
      return afterClosed(screen, happening.connection, happening.closed);
    case "highlight_over": {
      // The session may have been lost since.
      if (screen.kind !== "in_session") {
        return unchanged(screen);
      }
      const still = (highlighted: ReadonlyMap<number, number>) =>
        new Map([...highlighted].filter(([, correction]) => correction !== happening.correction));
      return {
        screen: {
          ...screen,
          highlighted: still(screen.highlighted),
          highlightedBubbles: still(screen.highlightedBubbles),
        },
        effects: [],
      };
    }
  }
}

/**
 * How `line`, one of the lines `screen` shows, looks: a Saved line a correction just changed is tinted, so a reader
 * sees it changed, fading in and out, or at once for a reader who prefers reduced motion.
 */
export function lineLook(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
  line: LineShown,
  reducedMotion: boolean,
): { readonly backgroundColor?: string; readonly transition?: string } {
  return look(line.kind === "line_saved" && screen.highlighted.has(line.id), reducedMotion);
}

/**
 * How `bubble`, one of the Bubbles `screen` shows, looks: tinted as a corrected Saved line is when a correction just
 * changed it.
 */
export function bubbleLook(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
  bubble: Bubble,
  reducedMotion: boolean,
): { readonly backgroundColor?: string; readonly transition?: string } {
  return look(screen.highlightedBubbles.has(bubble.id), reducedMotion);
}

function look(
  tinted: boolean,
  reducedMotion: boolean,
): { readonly backgroundColor?: string; readonly transition?: string } {
  const tint = tinted ? { backgroundColor: "#fff4c2" } : {};
  return reducedMotion ? tint : { ...tint, transition: "background-color 0.6s ease" };
}

/**
 * Who `screen` shows said a line or Bubble of the Temporary voice numbered `voice`: its Voice name, else "Voice"
 * and its number, or nothing for 0, a Bubble with no voice yet.
 */
export function voiceShown(screen: Extract<Screen, { readonly kind: "in_session" }>, voice: number): string {
  return voice === 0 ? "" : (screen.names.get(voice) ?? `Voice ${voice}`);
}

// Whether `screen` is one the page may show once the session a recorder was starting for is lost, the person perhaps
// having tapped to start again: a recorder of that session that only then finishes starting is let go, and one that
// only then fails changes nothing.
function movedOnSinceItsSessionWasLost(screen: Screen): boolean {
  switch (screen.kind) {
    case "session_lost":
    case "starting":
    case "start_failed":
    case "joining":
      return true;
    case "in_session":
      return screen.recorder.kind === "ready";
    case "start":
      return false;
  }
}

// What the page shows when its ask to start a session got no answer it could read.
const unreached: Step = {
  screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." },
  effects: [],
};

// What the page shows when the Front desk doesn't let its ask to start a session in, as without the Owner pass.
const notLetIn: Step = {
  screen: { kind: "start_failed", why: "Sessions can only be started by invitation for now." },
  effects: [],
};

// The mic with the browser's own clean-up switched off (ADR 120), and no rate asked, so it records at the phone's own
// (ADR 120).
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

// What the person is told when a Phone connection closes as `closed` and the page can't go on in the session. Every
// close is named, so a new one fails the type check until it has its words (ADR 111).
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
      return closedWithoutRecording(screen.kind, lost, connection);
    case "in_session":
      if (screen.recorder.kind !== "recording") {
        return closedWithoutRecording(screen.recorder.kind, lost, connection);
      }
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

// The page is told its state once, while joining, and then each Saved line, each Live line as it changes and ends, and
// each change of its Saved lines' voice, each correction, and each voice's Voice name.
function afterTold(screen: Screen, message: ToPhone): Step {
  switch (message.kind) {
    // The Host's page shows nothing new with the invite yet; sharing the Invite link comes with the Host's session
    // screen.
    case "hosts_phone":
    case "guests_phone":
      assertShowing(screen, "joining");
      return {
        screen: {
          kind: "in_session",
          audioAddress: connectionAddress(screen.sessionAddress, message.audio_path),
          lines: [],
          bubbles: [],
          readsBubbles: false,
          names: new Map(),
          highlighted: new Map(),
          highlightedBubbles: new Map(),
          corrections: 0,
          recorder: { kind: "ready" },
        },
        effects: [],
      };
    case "line_saved":
    case "live_line":
    case "live_line_ended":
    case "voice_changed":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, lines: linesShown([...screen.lines, message]) }, effects: [] };
    // Each line and Bubble it changed was sent again just before; each is highlighted for about 2 seconds.
    case "corrected": {
      assertShowing(screen, "in_session");
      const correction = screen.corrections + 1;
      const highlighted = new Map(screen.highlighted);
      for (const line of message.lines) {
        highlighted.set(line, correction);
      }
      const highlightedBubbles = new Map(screen.highlightedBubbles);
      for (const bubble of message.bubbles) {
        highlightedBubbles.set(bubble, correction);
      }
      return {
        screen: { ...screen, highlighted, highlightedBubbles, corrections: correction },
        effects: [{ kind: "highlight_for", seconds: 2, correction }],
      };
    }
    // A voice's lines and Bubbles show its Voice name, as the Stand-in Phone shows them (spec #615, story 23).
    case "voice_named":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, names: new Map(screen.names).set(message.voice, message.name) }, effects: [] };
    // Sent only to a Phone reading a language other than the spoken one; the page offers no choice yet (spec #470).
    // shortcut: lines show until its first Bubble arrives; read the Phone's Reading language once the page offers a choice.
    case "bubble":
    case "bubble_ended":
      assertShowing(screen, "in_session");
      return {
        screen: { ...screen, bubbles: bubblesShown([...screen.bubbles, message]), readsBubbles: true },
        effects: [],
      };
  }
}

// The text connection closed, as `lost` says, while the page showed `shown` and held no audio connection.
function closedWithoutRecording(shown: string, lost: Screen, connection: Connection): Step {
  if (connection === "audio") {
    throw new Error(`The page's audio connection closed while showing ${shown}`);
  }
  return { screen: lost, effects: [{ kind: "let_go", connection: "text" }] };
}

function afterRecorderTold(screen: Screen, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page (ADR 120).
    case "timing_check":
      return {
        screen,
        effects: [{ kind: "tell_session", connection: "audio", message: answerTimingCheck(message, at) }],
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

// The page goes on showing `screen` and does nothing, as for a message it can't read, so one bad message never breaks
// the screen.
function unchanged(screen: Screen): Step {
  return { screen, effects: [] };
}

// What the page does on a happening holds only while its recorder's part is `kind`; on any other screen the happening is
// a bug.
function assertRecorder<Kind extends RecorderPart["kind"]>(
  screen: Screen,
  kind: Kind,
): asserts screen is Extract<Screen, { readonly kind: "in_session" }> & {
  readonly recorder: Extract<RecorderPart, { readonly kind: Kind }>;
} {
  assertShowing(screen, "in_session");
  if (screen.recorder.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while its recorder was ${screen.recorder.kind}`);
  }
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
