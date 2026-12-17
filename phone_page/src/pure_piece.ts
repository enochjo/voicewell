// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// The runner, main.tsx, only does those things and draws the screen: what arrives comes here as it was received, and
// what is sent leaves here finished. The Phone link's browser half holds the rules of every connection, reading what
// arrives and writing what is sent, and this piece only calls them.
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
  type FromPhoneOnText,
  heard,
  markHeader,
  notLetInStatus,
  ownerPassHeader,
  type PhoneRecorder,
  readSessionStart,
  readStartProgress,
  readToPhone,
  readToRecorder,
  type SessionLanguages,
  type ShownWord,
  type StartProgress,
  type ToPhone,
  type ToRecorder,
  tapToRecord,
  targetLanguageDeviceTags,
  targetLanguages,
} from "./phone_link";

/** One of the page's Phone connections, by name: its text connection, "text", or its audio connection, "audio". */
export type Connection = "text" | "audio";

/**
 * What the page shows, with what it keeps to do next. In a session, the session's part, with the Bubbles shown, is
 * kept apart from the recorder's part, so the Bubbles stay shown whatever the recorder does.
 */
export type Screen =
  // A way to start a session: the "I speak" grid, with the Target language `speaks` chosen, or none yet, and Start.
  | { readonly kind: "start"; readonly speaks: string | null }
  // A session is starting, the Host speaking `speaks`, and the page waits for the Front desk's answer.
  | { readonly kind: "starting"; readonly speaks: string }
  // The session the page keeps `mark` for is starting or live, and the page asks the Front desk how it is going until
  // it is sent in, speaking `speaks`; it shows the start-up bar from the first answer, at `stage`, else none yet.
  | {
      readonly kind: "starting_up";
      readonly speaks: string | null;
      readonly mark: string;
      readonly stage: StartUpStage | null;
    }
  // The page has opened its Phone connection to the session at `sessionAddress` and waits to be told it is ready.
  // It shows the same as starting. The Host chose `speaks` before starting; a Guest's page starts in it, its device's
  // language, or in none. A page sent in by the Front desk keeps the `mark` it was sent in for; one opened from an
  // Invite link keeps none.
  | {
      readonly kind: "joining";
      readonly sessionAddress: string;
      readonly speaks: string | null;
      readonly mark: string | null;
    }
  // The session couldn't start: `why`, in words for the Host, and a way to start again, still speaking `speaks`.
  | { readonly kind: "start_failed"; readonly why: string; readonly speaks: string | null }
  // One of the page's Phone connections closed: `why`, in words for the person, and a way to start a session. It shows
  // the same as start_failed.
  | { readonly kind: "session_lost"; readonly why: string; readonly speaks: string | null }
  // The session has ended for everyone, and shows nothing more of it. The Host's page, which `hosted` it, offers to
  // start another, speaking `speaks`; a Guest's offers nothing.
  | { readonly kind: "session_ended"; readonly speaks: string | null; readonly hosted: boolean }
  // The page is in the session, where the Phone's audio connection opens at `audioAddress`. Until it has `joined`, a
  // Guest's page shows the "I speak" grid and Join. It shows the `bubbles` it was sent, as the Phone link shows them,
  // and its feed's `notes` among them, beside its recorder's part, each voice by the
  // Voice name last told it, in `names`, and nothing of the lines it is sent. Each Bubble a correction changed in the
  // last 2 seconds is `highlightedBubbles`, by its id, with the number of the last correction that changed it, of the
  // `corrections` it was told of so far. It keeps the Target language it `speaks`, the session's `sourceLanguages`,
  // and how many Phones are `here`, which its `menu` shows, closed or open at one of its panels. The Host's page is `hosting` the session at its Session address, which
  // lets in a Guest's Phone with its invite; a Guest's page hosts nothing. While someone names a voice, the Bubble they
  // tapped is `naming`, grown into the naming card as it was when tapped; else it is null. Once Copy link has copied
  // the Invite link, `linkCopied` holds for a moment.
  | {
      readonly kind: "in_session";
      readonly audioAddress: string;
      readonly hosting: { readonly sessionAddress: string; readonly invite: string } | null;
      readonly bubbles: readonly Bubble[];
      readonly names: ReadonlyMap<number, string>;
      readonly highlightedBubbles: ReadonlyMap<number, number>;
      readonly corrections: number;
      readonly recorder: RecorderPart;
      readonly speaks: string | null;
      readonly joined: boolean;
      readonly sourceLanguages: readonly string[];
      readonly here: number;
      readonly notes: readonly Note[];
      readonly naming: Bubble | null;
      readonly mark: string | null;
      readonly menu: Menu;
      readonly linkCopied: boolean;
    };

/** How far a start has got: the GPU isn't running yet, or its session has been setting up since the page's clock read
 * `since`, in seconds. */
export type StartUpStage = { readonly kind: "getting_a_gpu" } | { readonly kind: "setting_up"; readonly since: number };

/**
 * The menu, as shown: only its button, "closed"; grown into its panel of `items`; or at one item's own panel, Invite
 * people, I speak, or End session, which asks the Host to confirm.
 */
export type Menu = "closed" | "items" | "invite_people" | "i_speak" | "end_session";

/** One item the menu's panel offers; the Host's offers Invite people and End session too. */
export type MenuItem = "invite_people" | "i_speak" | "mic" | "end_session";

/**
 * A note in the feed, of a change of the Source languages or that the Group's voices couldn't be read: its `text`,
 * shown after each Bubble up to the id `after`.
 */
export interface Note {
  readonly after: number;
  readonly text: string;
}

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
  // The person chose "I speak `language`", one of the Target languages by its code, on the grid or in the menu.
  | { readonly kind: "speaks_chosen"; readonly language: string }
  // A Guest tapped to join, speaking the language chosen.
  | { readonly kind: "join_tapped" }
  // The Front desk answered the page's ask to start a session with `status` and `text`, as received.
  | { readonly kind: "front_desk_answered"; readonly status: number; readonly text: string }
  // The page's ask to start a session got no answer, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // The Front desk answered the page's ask of how its start is going with `text`, as received, when the page's own
  // clock read `at`.
  | { readonly kind: "progress_answered"; readonly text: string; readonly at: number }
  // The page's ask of how its start is going got no answer.
  | { readonly kind: "progress_unreached" }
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
  // The highlight of the Bubbles the correction numbered `correction` changed has shown for its time.
  | { readonly kind: "highlight_over"; readonly correction: number }
  // The person tapped the Bubble numbered `bubble`, one the page shows.
  | { readonly kind: "bubble_tapped"; readonly bubble: number }
  // The person tapped Save on the naming card, with `name` typed in its text box, as typed.
  | { readonly kind: "name_saved"; readonly name: string }
  // The person closed the naming card without saving, tapping beside it.
  | { readonly kind: "naming_closed" }
  // The person tapped the menu button, ≡ while closed and × while open.
  | { readonly kind: "menu_tapped" }
  // The person tapped `item` on the menu's panel, one it offers.
  | { readonly kind: "menu_item_tapped"; readonly item: MenuItem }
  // The person tapped back, from one item's own panel to the menu's panel.
  | { readonly kind: "menu_back_tapped" }
  // The Host confirmed, on End session's own panel, that the session ends for everyone.
  | { readonly kind: "end_confirmed" }
  // The Host tapped Copy link, to copy the Invite link, `link`.
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  // The Invite link was copied.
  | { readonly kind: "link_copied" }
  // Copied has shown for its time.
  | { readonly kind: "copied_over" };

/** Something the page does. */
export type Effect =
  // Keep `ownerPass`, the Owner pass, in the browser's own storage, and show `address` in the address bar instead.
  | { readonly kind: "keep_owner_pass"; readonly ownerPass: string; readonly address: string }
  // Ask the Front desk to start a session, where the Phone link's startSession says, with `headers`; its answer comes
  // back as front_desk_answered, or front_desk_unreached.
  | { readonly kind: "start_session"; readonly headers: Readonly<Record<string, string>> }
  // Keep `mark`, the mark that gets this Phone back into the session it started or joined, in the browser's own
  // storage, in place of any kept before.
  | { readonly kind: "keep_mark"; readonly mark: string }
  // After `after` seconds, ask the Front desk how the start is going, where the Phone link's startProgress says, with
  // `headers`; its answer comes back as progress_answered, or progress_unreached.
  | { readonly kind: "ask_progress"; readonly after: number; readonly headers: Readonly<Record<string, string>> }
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
  | { readonly kind: "tell_session"; readonly connection: "text"; readonly message: FromPhoneOnText }
  // Send `frame`, one stretch of the Recording as the Phone link's audioFrame makes it, as one binary message on the
  // Phone connection `connection`.
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer }
  // Let go of the Phone connection `connection` and, for the audio connection, the mic; nothing more comes back from it.
  | { readonly kind: "let_go"; readonly connection: Connection }
  // After `seconds`, come back as highlight_over for the correction numbered `correction`.
  | { readonly kind: "highlight_for"; readonly seconds: number; readonly correction: number }
  // Copy `text` for pasting anywhere; once copied, come back as link_copied. A page that may not copy does nothing.
  | { readonly kind: "copy"; readonly text: string }
  // After `seconds`, come back as copied_over.
  | { readonly kind: "copied_for"; readonly seconds: number };

/** What the page shows next, and what it does, in this order. */
export interface Step {
  readonly screen: Screen;
  readonly effects: readonly Effect[];
}

/**
 * What the page shows and does when it opens at `pageAddress`, its whole address at the Front desk, on a device set to
 * `deviceLanguages`, as the browser gives them, most preferred first, keeping `keptMark`, or null for none. Opened from
 * an Invite link, which carries the Session address and the session's invite after #, which the browser never sends
 * on, it joins that session as a Guest's Phone; keeping a mark, it asks the Front desk to get back into its session;
 * else it offers to start a session. Either way it starts in the device's first language a Phone reads in, or in
 * none. Opened with the Owner pass after #, as `#owner=…`, it keeps the pass and takes it out of the address bar.
 */
export function opened(
  pageAddress: string,
  deviceLanguages: readonly string[] = [],
  keptMark: string | null = null,
): Step {
  const address = new URL(pageAddress);
  const speaks = readableOf(deviceLanguages);
  const hidden = new URLSearchParams(address.hash.slice(1));
  const ownerPass = hidden.get("owner");
  if (ownerPass !== null) {
    address.hash = "";
    return {
      screen: { kind: "start", speaks },
      effects: [{ kind: "keep_owner_pass", ownerPass, address: address.toString() }],
    };
  }
  const sessionAddress = hidden.get(SESSION_ADDRESS);
  const invite = hidden.get(INVITE);
  if (sessionAddress !== null && invite !== null) {
    return join(sessionAddress, { invite }, speaks, null);
  }
  if (keptMark !== null) {
    return startingUp(speaks, keptMark, 0);
  }
  return { screen: { kind: "start", speaks }, effects: [] };
}

// The page asks how the start it keeps `mark` for is going in `after` seconds, showing no start-up bar until answered.
function startingUp(speaks: string | null, mark: string, after: number): Step {
  return { screen: { kind: "starting_up", speaks, mark, stage: null }, effects: [askingProgress(mark, after)] };
}

function askingProgress(mark: string, after: number): Effect {
  return { kind: "ask_progress", after, headers: { [markHeader]: mark } };
}

// The names an Invite link gives, in its hidden part, the Session address and the session's invite by.
const SESSION_ADDRESS = "session_address";
const INVITE = "invite";

/**
 * The Invite link the Host's page shows as its first Bubble, for the Phone page opened at `pageAddress`: any Phone
 * that opens it joins the session as a Guest's Phone. Null on a Guest's page, which shows no invite.
 */
export function inviteShown(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
  pageAddress: string,
): string | null {
  if (screen.hosting === null) {
    return null;
  }
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({
    [SESSION_ADDRESS]: screen.hosting.sessionAddress,
    [INVITE]: screen.hosting.invite,
  }).toString();
  return link.toString();
}

// The code of the first of `deviceLanguages`, BCP 47 tags such as "ko-KR", that a Phone reads in, or null for none.
function readableOf(deviceLanguages: readonly string[]): string | null {
  for (const tag of deviceLanguages) {
    const language = tag.split("-")[0]?.toLowerCase();
    const found = Object.entries(targetLanguageDeviceTags).find(([, deviceTag]) => deviceTag === language);
    if (found !== undefined) {
      return found[0];
    }
  }
  return null;
}

/**
 * What the page shows and does after `happening`, while it shows `screen`. The same inputs always give the same step.
 * A happening that can't come on the screen shown, such as a tap to record before the session is ready, is a bug and
 * throws.
 */
export function next(screen: Screen, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped":
      if (!("speaks" in screen) || screen.speaks === null) {
        // Start shows only once a language is chosen.
        return unchanged(screen);
      }
      return {
        screen: { kind: "starting", speaks: screen.speaks },
        effects: [
          {
            kind: "start_session",
            headers: happening.ownerPass === null ? {} : { [ownerPassHeader]: happening.ownerPass },
          },
        ],
      };
    case "front_desk_answered": {
      assertShowing(screen, "starting");
      if (happening.status === notLetInStatus) {
        return failed(notLetIn, screen.speaks);
      }
      // An answer the page can't read, such as an error page from on the way, is taken as no answer.
      const answer = readSessionStart(happening.text);
      return answer === undefined ? failed(unreached, screen.speaks) : afterStarting(answer.mark, screen.speaks);
    }
    case "front_desk_unreached":
      assertShowing(screen, "starting");
      return failed(unreached, screen.speaks);
    case "progress_answered": {
      assertShowing(screen, "starting_up");
      const answer = readStartProgress(happening.text);
      // One the page can't read, such as an error page from on the way, is asked again, as is one never answered.
      return answer === undefined ? askedAgain(screen) : afterProgress(screen, answer, happening.at);
    }
    case "progress_unreached":
      assertShowing(screen, "starting_up");
      return askedAgain(screen);
    case "speaks_chosen":
      return afterChoosing(screen, happening.language);
    case "join_tapped":
      assertShowing(screen, "in_session");
      if (screen.speaks === null) {
        return unchanged(screen);
      }
      return { screen: { ...screen, joined: true }, effects: [speaking(screen.speaks)] };
    case "message_arrived": {
      const message = readToPhone(happening.text);
      return message === undefined ? unchanged(screen) : afterTold(screen, message);
    }
    case "record_tapped":
      assertRecorder(screen, "ready");
      return startRecording(screen);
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
      const highlightedBubbles = new Map(
        [...screen.highlightedBubbles].filter(([, correction]) => correction !== happening.correction),
      );
      return { screen: { ...screen, highlightedBubbles }, effects: [] };
    }
    case "bubble_tapped": {
      assertShowing(screen, "in_session");
      // A Bubble with no voice yet has no one to name.
      const naming = screen.bubbles.find((bubble) => bubble.id === happening.bubble && bubble.voice !== 0);
      return naming === undefined ? unchanged(screen) : { screen: { ...screen, naming }, effects: [] };
    }
    case "name_saved": {
      assertShowing(screen, "in_session");
      if (screen.naming === null) {
        throw new Error("The page got a name saved while showing no naming card");
      }
      const name = happening.name.trim();
      if (name === "") {
        return unchanged(screen);
      }
      // The name shows once the session tells every Phone, this one too.
      return {
        screen: { ...screen, naming: null },
        effects: [
          {
            kind: "tell_session",
            connection: "text",
            message: { kind: "name_voice", voice: screen.naming.voice, name },
          },
        ],
      };
    }
    case "naming_closed":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, naming: null }, effects: [] };
    case "menu_tapped":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, menu: screen.menu === "closed" ? "items" : "closed" }, effects: [] };
    case "menu_item_tapped":
      assertShowing(screen, "in_session");
      return afterMenuItem(screen, happening.item);
    case "menu_back_tapped":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, menu: "items" }, effects: [] };
    // The page shows the session has ended once the session tells every Phone, this one too.
    case "end_confirmed":
      assertShowing(screen, "in_session");
      return {
        screen: { ...screen, menu: "closed" },
        effects: [{ kind: "tell_session", connection: "text", message: { kind: "end_session" } }],
      };
    case "copy_link_tapped":
      assertShowing(screen, "in_session");
      return { screen, effects: [{ kind: "copy", text: happening.link }] };
    case "link_copied":
      // The session may have ended since.
      if (screen.kind !== "in_session") {
        return unchanged(screen);
      }
      return { screen: { ...screen, linkCopied: true }, effects: [{ kind: "copied_for", seconds: 2 }] };
    case "copied_over":
      if (screen.kind !== "in_session") {
        return unchanged(screen);
      }
      return { screen: { ...screen, linkCopied: false }, effects: [] };
  }
}

/** What Copy link on `screen` says: that it copied, for a moment once it has. */
export function copyLinkLabel(screen: Extract<Screen, { readonly kind: "in_session" }>): "Copy link" | "Copied" {
  return screen.linkCopied ? "Copied" : "Copy link";
}

/** What the page shows where the Group's name will go: sessions belong to no named Group yet. */
export const GROUP_NAME = "Voicewell";

/** The title of the menu open on `screen`: the Group's name over its items, or the open item's own. */
export function menuTitle(screen: Extract<Screen, { readonly kind: "in_session" }>): string {
  switch (screen.menu) {
    case "closed":
      return "";
    case "items":
      return GROUP_NAME;
    case "invite_people":
      return "Invite people";
    case "i_speak":
      return "I speak";
    case "end_session":
      return "End the session for everyone?";
  }
}

/** The words of the invite the Host's page shows as its first Bubble, around the Invite link's QR code. */
export const INVITE_BUBBLE = {
  title: "Invite the room",
  hint: "Scan with a phone camera, or",
  note: "Only you see this",
} as const;

/**
 * Each item the menu's panel on `screen` offers, in order, with its label, what it is set to, if anything, and its
 * `look`: an item that opens a panel of its own, one switched on and off in place, or the one that ends the session.
 */
export function menuItems(screen: Extract<Screen, { readonly kind: "in_session" }>): readonly {
  readonly item: MenuItem;
  readonly label: string;
  readonly value: string | null;
  readonly look: "opens" | "switches" | "ends";
}[] {
  const everyones = [
    {
      item: "i_speak",
      label: "I speak",
      value: screen.speaks === null ? null : nameOf(screen.speaks),
      look: "opens",
    },
    { item: "mic", label: "Mic", value: screen.recorder.kind === "recording" ? "On" : "Off", look: "switches" },
  ] as const;
  const hosts = [{ item: "invite_people", label: "Invite people", value: null, look: "opens" }] as const;
  const hostsLast = [{ item: "end_session", label: "End session", value: null, look: "ends" }] as const;
  return screen.hosting === null ? everyones : [...hosts, ...everyones, ...hostsLast];
}

// The person tapped `item` on the menu's panel on `screen`: Invite people, I speak and End session open their own
// panels, and Mic turns recording on, or off, letting go of the mic. A tap while the mic is still opening waits for it.
function afterMenuItem(screen: Extract<Screen, { readonly kind: "in_session" }>, item: MenuItem): Step {
  switch (item) {
    case "invite_people":
    case "i_speak":
    case "end_session":
      return { screen: { ...screen, menu: item }, effects: [] };
    case "mic":
      switch (screen.recorder.kind) {
        case "ready":
          return startRecording(screen);
        case "record_starting":
          return unchanged(screen);
        case "recording":
          return {
            screen: { ...screen, recorder: { kind: "ready" } },
            effects: [{ kind: "let_go", connection: "audio" }],
          };
      }
  }
}

// Asking for the mic and the audio connection, on `screen`, ready to record.
function startRecording(screen: Extract<Screen, { readonly kind: "in_session" }>): Step {
  return {
    screen: { ...screen, recorder: { kind: "record_starting" } },
    effects: [{ kind: "record", connection: "audio", mic: rawMic, address: screen.audioAddress }],
  };
}

/**
 * What the naming card on `screen` shows: who said the Bubble tapped, as its Bubbles show them, and its words in the
 * Target language, those that may still change too; null while no one is naming a voice.
 */
export function namingCard(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
): { readonly who: string; readonly said: readonly ShownWord[] } | null {
  if (screen.naming === null) {
    return null;
  }
  return { who: voiceShown(screen, screen.naming.voice), said: [...screen.naming.translated, ...screen.naming.spoken] };
}

/**
 * How `bubble`, one of the Bubbles `screen` shows, looks: a Bubble a correction just changed is tinted, so a reader
 * sees it changed, fading in and out, or at once for a reader who prefers reduced motion.
 */
export function bubbleLook(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
  bubble: Bubble,
  reducedMotion: boolean,
): { readonly backgroundColor?: string; readonly transition?: string } {
  return look(screen.highlightedBubbles.has(bubble.id), reducedMotion);
}

// The name of the Speaking cue's pulse, which the page defines once.
export const SPEAKING_CUE_PULSE = "speaking-cue";

/**
 * The Speaking cue `bubble` shows after its words while more of them may still show, pulsing, or still for a reader
 * who prefers reduced motion; null while it shows none.
 */
export function speakingCue(
  bubble: Bubble,
  reducedMotion: boolean,
): { readonly text: string; readonly animation?: string } | null {
  if (!bubble.speaking) {
    return null;
  }
  return reducedMotion ? { text: "• • •" } : { text: "• • •", animation: `${SPEAKING_CUE_PULSE} 1.2s infinite` };
}

/**
 * The words heard behind `bubble`'s translation, which it shows in small text beneath it, or null for none, as for a
 * Bubble read as heard.
 */
export function wordsBeneath(bubble: Bubble): readonly ShownWord[] | null {
  return bubble.heard.length === 0 ? null : bubble.heard;
}

function look(
  tinted: boolean,
  reducedMotion: boolean,
): { readonly backgroundColor?: string; readonly transition?: string } {
  const tint = tinted ? { backgroundColor: "#fff4c2" } : {};
  return reducedMotion ? tint : { ...tint, transition: "background-color 0.6s ease" };
}

/**
 * Who `screen` shows said a Bubble of the Voice numbered `voice`: its Voice name, else "Voice" and its
 * number, or nothing for 0, a Bubble with no voice yet.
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
    case "session_ended":
    case "starting":
    case "starting_up":
    case "start_failed":
    case "joining":
      return true;
    case "in_session":
      return screen.recorder.kind === "ready";
    case "start":
      return false;
  }
}

// Why the page shows its ask to start a session failed, when it got no answer it could read.
const unreached = "Voicewell couldn't be reached. Please try again.";

// Why, when the Front desk doesn't let its ask to start a session in, as without the Owner pass.
const notLetIn = "Sessions can only be started by invitation for now.";

// The page shows its ask to start a session failed, for `why`, still speaking `speaks`.
function failed(why: string, speaks: string | null): Step {
  return { screen: { kind: "start_failed", why, speaks }, effects: [] };
}

// The person chose "I speak `language`" while the page shows `screen`. In a session it has joined, the session is told;
// the Bubbles it shows stay as they were, and only speech from then on comes in `language`.
function afterChoosing(screen: Screen, language: string): Step {
  switch (screen.kind) {
    case "start":
    case "start_failed":
    case "session_lost":
      return { screen: { ...screen, speaks: language }, effects: [] };
    case "in_session":
      if (!screen.joined) {
        return { screen: { ...screen, speaks: language }, effects: [] };
      }
      // Chosen on the menu's I speak panel, which goes back to the menu's panel to show it.
      return {
        screen: { ...screen, speaks: language, menu: "items" },
        effects: [speaking(language)],
      };
    case "starting":
    case "starting_up":
    case "joining":
    case "session_ended":
      throw new Error(`The page got a choice of language while showing ${screen.kind}`);
  }
}

// Telling the session the page's reader speaks `language`.
function speaking(language: string): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language } };
}

/**
 * The line the menu's panel on `screen` shows about the session: "Transcribing" in the one Source language to its
 * reader, else "Translating" between each language involved, the Source languages and the reader's; then how many are here.
 */
export function aboutSession(screen: Extract<Screen, { readonly kind: "in_session" }>): string {
  const involved = [...new Set([...screen.sourceLanguages, ...(screen.speaks === null ? [] : [screen.speaks])])];
  const transcribing =
    screen.sourceLanguages.length === 0 || (screen.sourceLanguages.length === 1 && involved.length === 1);
  const tag = transcribing
    ? ["Transcribing", ...screen.sourceLanguages.map(nameOf)].join(" · ")
    : `Translating · ${involved.map(nameOf).join(" ⇄ ")}`;
  return `${tag} · ${screen.here} here`;
}

/** What `screen`'s feed shows, in order: each Bubble, and each note after the Bubbles before it. */
export function feedShown(
  screen: Extract<Screen, { readonly kind: "in_session" }>,
): readonly (
  | { readonly kind: "bubble"; readonly bubble: Bubble }
  | { readonly kind: "note"; readonly text: string }
)[] {
  const feed: (
    | { readonly kind: "bubble"; readonly bubble: Bubble }
    | { readonly kind: "note"; readonly text: string }
  )[] = [];
  let notes = 0;
  for (const bubble of screen.bubbles) {
    for (; notes < screen.notes.length && (screen.notes[notes] as Note).after < bubble.id; notes += 1) {
      feed.push({ kind: "note", text: (screen.notes[notes] as Note).text });
    }
    feed.push({ kind: "bubble", bubble });
  }
  for (const note of screen.notes.slice(notes)) {
    feed.push({ kind: "note", text: note.text });
  }
  return feed;
}

/** The mark `bubble` shows when no Phone speaks its language, so it shows as heard, untranslated; else null. */
export function notTranslatedMark(bubble: Bubble): string | null {
  return bubble.not_translated ? "Another language · not translated" : null;
}

/** The name a reader sees of the Target language `code`, in its own script. */
export function nameOf(code: string): string {
  return targetLanguages[code as keyof typeof targetLanguages] ?? code;
}

// The session's languages, as `message` tells them, on `screen`; a change of its Source languages, once it has joined,
// is noted in its feed, unless the session had none before, as the Host's first choice.
function afterLanguagesTold(screen: Extract<Screen, { readonly kind: "in_session" }>, message: SessionLanguages): Step {
  const sourceLanguages = message.spoken;
  const speaks = screen.speaks ?? (screen.joined ? null : (sourceLanguages[0] ?? null));
  const before = screen.sourceLanguages;
  const changed =
    sourceLanguages.length !== before.length || sourceLanguages.some((language) => !before.includes(language));
  const noted = screen.joined && changed && before.length > 0;
  const after = Math.max(-1, ...screen.bubbles.map((bubble) => bubble.id));
  const notes = noted ? [...screen.notes, { after, text: noteOf(before, message) }] : screen.notes;
  return { screen: { ...screen, speaks, sourceLanguages, here: message.here, notes }, effects: [] };
}

// The note of the change `message` tells, the session's Source languages having been `before`: who changed, then what is translated now.
function noteOf(before: readonly string[], message: SessionLanguages): string {
  const name = message.language === null ? "" : nameOf(message.language);
  const who = message.yours ? "You" : "Someone";
  const why =
    message.change === "left"
      ? `${who} left${name === "" ? "" : `, who spoke ${name}`}`
      : message.change === "changed"
        ? `${who} now ${message.yours ? "speak" : "speaks"} ${name}`
        : `${who} joined, speaking ${name}`;
  const added = message.spoken.filter((language) => !before.includes(language)).map(nameOf);
  const gone = before.filter((language) => !message.spoken.includes(language)).map(nameOf);
  const parts = [why];
  if (message.spoken.length === 1) {
    parts.push(`now transcribing ${nameOf(message.spoken[0] as string)}`);
  } else {
    if (added.length > 0) {
      parts.push(`now translating ${added.join(", ")}`);
    }
    if (gone.length > 0) {
      parts.push(`${gone.join(", ")} no longer translated`);
    }
  }
  return parts.join(" · ");
}

// The mic with the browser's own clean-up switched off, and no rate asked, so it records at the phone's own.
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

// What the person is told when a Phone connection closes as `closed` and the page can't go on in the session. Every
// close is named, so a new one fails the type check until it has its words.
const lostBecause: { readonly [Closed in ClosedAs]: string } = {
  NOT_LET_IN: "This link doesn't let you into the session.",
  DROPPED: "The connection to the session was lost. Please try again.",
};

// A Phone connection closed as `closed`. Either one closing ends the session for the page: it says why, and lets go of
// every connection it holds and the mic. A Recording started while it was let go is let go of as it starts. The text
// connection is open from joining on, and the audio connection only while recording.
function afterClosed(screen: Screen, connection: Connection, closed: ClosedAs): Step {
  const speaks = "speaks" in screen ? screen.speaks : null;
  const lost = { kind: "session_lost", why: lostBecause[closed], speaks } as const;
  switch (screen.kind) {
    case "joining":
    case "in_session": {
      const recording = screen.kind === "in_session" && screen.recorder.kind === "recording";
      if (connection === "audio" && !recording) {
        throw new Error(`The page's audio connection closed while showing ${screen.kind} without recording`);
      }
      const lettingGo: Effect[] = recording
        ? [
            { kind: "let_go", connection: "text" },
            { kind: "let_go", connection: "audio" },
          ]
        : [{ kind: "let_go", connection: "text" }];
      // A dropped page keeping a mark gets back in through the Front desk, after a pause, so a session it can't reach
      // isn't asked for without one.
      if (closed === "DROPPED" && screen.mark !== null) {
        const back = startingUp(speaks, screen.mark, 2);
        return { screen: back.screen, effects: [...lettingGo, ...back.effects] };
      }
      return { screen: lost, effects: lettingGo };
    }
    case "start":
    case "starting":
    case "starting_up":
    case "start_failed":
    case "session_lost":
    case "session_ended":
      throw new Error(`The page's ${connection} connection closed while showing ${screen.kind}`);
  }
}

// The page is told its state once, while joining, and then each Saved line, each Live line as it changes and ends,
// each change of its Saved lines' voice, each correction, each voice's Voice name, and each Bubble as it changes and
// ends.
function afterTold(screen: Screen, message: ToPhone): Step {
  switch (message.kind) {
    // The Host's page chose what it speaks before starting, so tells the session at once and is in; a Guest's page
    // shows the "I speak" grid and Join first.
    case "hosts_phone":
    case "guests_phone": {
      assertShowing(screen, "joining");
      const joined = message.kind === "hosts_phone" && screen.speaks !== null;
      return {
        screen: {
          kind: "in_session",
          audioAddress: connectionAddress(screen.sessionAddress, message.audio_path),
          hosting:
            message.kind === "hosts_phone" ? { sessionAddress: screen.sessionAddress, invite: message.invite } : null,
          bubbles: [],
          names: new Map(),
          highlightedBubbles: new Map(),
          corrections: 0,
          recorder: { kind: "ready" },
          speaks: screen.speaks,
          joined,
          sourceLanguages: [],
          here: 0,
          notes: [],
          naming: null,
          mark: screen.mark,
          menu: "closed",
          linkCopied: false,
        },
        effects: joined && screen.speaks !== null ? [speaking(screen.speaks)] : [],
      };
    }
    case "session_languages":
      assertShowing(screen, "in_session");
      return afterLanguagesTold(screen, message);
    // The page shows Bubbles alone, which the session sends again as their lines change.
    case "line_saved":
    case "live_line":
    case "live_line_ended":
    case "voice_changed":
      assertShowing(screen, "in_session");
      return unchanged(screen);
    // Each Bubble it changed was sent again just before; each is highlighted for about 2 seconds.
    case "corrected": {
      assertShowing(screen, "in_session");
      const correction = screen.corrections + 1;
      const highlightedBubbles = new Map(screen.highlightedBubbles);
      for (const bubble of message.bubbles) {
        highlightedBubbles.set(bubble, correction);
      }
      return {
        screen: { ...screen, highlightedBubbles, corrections: correction },
        effects: [{ kind: "highlight_for", seconds: 2, correction }],
      };
    }
    // A voice's Bubbles show its Voice name, as the Stand-in Phone shows them (spec #615, story 23).
    case "voice_named":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, names: new Map(screen.names).set(message.voice, message.name) }, effects: [] };
    // Told the Host's Phone alone, as it is let in.
    case "voices_not_read": {
      assertShowing(screen, "in_session");
      const after = Math.max(-1, ...screen.bubbles.map((bubble) => bubble.id));
      const text = "Voices couldn't be loaded, so no one will be recognised or remembered this time";
      return { screen: { ...screen, notes: [...screen.notes, { after, text }] }, effects: [] };
    }
    // In the Phone's Target language, as heard or translated.
    case "bubble":
    case "bubble_ended":
      assertShowing(screen, "in_session");
      return { screen: { ...screen, bubbles: bubblesShown([...screen.bubbles, message]) }, effects: [] };
    // Nothing more comes of the session, so the page lets go of it, and of the mic.
    case "session_ended": {
      assertShowing(screen, "in_session");
      const lettingGo: Effect[] =
        screen.recorder.kind === "recording"
          ? [
              { kind: "let_go", connection: "text" },
              { kind: "let_go", connection: "audio" },
            ]
          : [{ kind: "let_go", connection: "text" }];
      return {
        screen: { kind: "session_ended", speaks: screen.speaks, hosted: screen.hosting !== null },
        effects: lettingGo,
      };
    }
  }
}

function afterRecorderTold(screen: Screen, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page.
    case "timing_check":
      return {
        screen,
        effects: [{ kind: "tell_session", connection: "audio", message: answerTimingCheck(message, at) }],
      };
  }
}

// The Front desk began the start, or the session already starting or live, for the Phone keeping `mark`.
function afterStarting(mark: string, speaks: string): Step {
  const asking = startingUp(speaks, mark, 0);
  return { screen: asking.screen, effects: [{ kind: "keep_mark", mark }, ...asking.effects] };
}

// The Front desk told the page how its start is going, `answer`, when the page's own clock read `at`.
function afterProgress(screen: StartingUp, answer: StartProgress, at: number): Step {
  switch (answer.kind) {
    case "getting_a_gpu":
      return askedAgain({ ...screen, stage: { kind: "getting_a_gpu" } });
    case "setting_up":
      return askedAgain({
        ...screen,
        stage: screen.stage?.kind === "setting_up" ? screen.stage : { kind: "setting_up", since: at },
      });
    case "way_in":
      return join(answer.session_address, { host_pass: answer.host_pass }, screen.speaks, screen.mark);
    case "guest_way_in":
      return join(answer.session_address, { invite: answer.invite }, screen.speaks, screen.mark);
    case "start_failed":
      return failed(answer.why, screen.speaks);
    // Its session has ended since, so the page offers to start one.
    case "session_gone":
      return { screen: { kind: "start", speaks: screen.speaks }, effects: [] };
  }
}

type StartingUp = Extract<Screen, { readonly kind: "starting_up" }>;

// The page asks again how its start is going in 2 seconds, still showing `screen`.
function askedAgain(screen: StartingUp): Step {
  return { screen, effects: [askingProgress(screen.mark, 2)] };
}

// About how long a session takes to set up once its GPU runs, in seconds (spec #930); guessed, until a real start is
// timed. The bar holds at FILLED_AT_MOST past it.
const SETTING_UP_SECONDS = 120;
const FILLED_AT_MOST = 0.95;

/**
 * The start-up bar `screen` shows when the page's own clock reads `at`: what it says and how much of it is filled,
 * from 0 to 1, or null before the Front desk has said how the start is going.
 */
export function startUpBar(
  screen: StartingUp,
  at: number,
): { readonly label: "Getting a GPU" | "Setting up"; readonly filled: number } | null {
  switch (screen.stage?.kind) {
    case undefined:
      return null;
    case "getting_a_gpu":
      return { label: "Getting a GPU", filled: 0 };
    case "setting_up":
      return { label: "Setting up", filled: Math.min((at - screen.stage.since) / SETTING_UP_SECONDS, FILLED_AT_MOST) };
  }
}

/** What the button that starts a session says on `screen`: Try again once a start has failed. */
export function startLabel(screen: Screen): "Start session" | "Try again" {
  return screen.kind === "start_failed" ? "Try again" : "Start session";
}

function join(sessionAddress: string, arrival: Arrival, speaks: string | null, mark: string | null): Step {
  return {
    screen: { kind: "joining", sessionAddress, speaks, mark },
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

// A Phone page opened from an Invite link, so the first message it receives that lets a Phone in takes it into the
// session. Never reached: a page made from what it was sent only shows.
const NEVER_REACHED = "http://nowhere/#session_address=http%3A%2F%2Fsession&invite=nowhere";

// The message that lets a Guest's Phone in, for a page let in before what it was sent.
const LET_IN: ToPhone = { kind: "guests_phone", audio_path: "/audio" };

/**
 * Every screen a Phone page showed, from `received`, each message it was sent and the second it arrived, in order:
 * the screen shown at any second, exactly as it was then, each message and each highlight's end taken at its own
 * second, none twice or skipped. A page `alreadyLetIn` is shown let in as a Guest's from the start, before its first
 * message; any other is shown joining until a message lets it in.
 */
export function screensShown(
  received: readonly { readonly at: number; readonly message: ToPhone }[],
  alreadyLetIn: boolean,
): (at: number) => Screen {
  const messages = alreadyLetIn ? [{ at: Number.NEGATIVE_INFINITY, message: LET_IN }, ...received] : received;
  let screen = opened(NEVER_REACHED).screen;
  const shown = [{ at: Number.NEGATIVE_INFINITY, screen }];
  const highlightsEnding: { at: number; correction: number }[] = [];
  const take = (at: number, step: Step) => {
    screen = step.screen;
    for (const effect of step.effects) {
      if (effect.kind === "highlight_for") {
        highlightsEnding.push({ at: at + effect.seconds, correction: effect.correction });
      }
    }
    shown.push({ at, screen });
  };
  const endHighlightsUntil = (until: number) => {
    highlightsEnding.sort((one, other) => one.at - other.at);
    for (let ending = highlightsEnding[0]; ending !== undefined && ending.at <= until; ending = highlightsEnding[0]) {
      highlightsEnding.shift();
      take(ending.at, next(screen, { kind: "highlight_over", correction: ending.correction }));
    }
  };
  for (const { at, message } of messages) {
    endHighlightsUntil(at);
    take(at, next(screen, { kind: "message_arrived", text: JSON.stringify(message) }));
  }
  endHighlightsUntil(Number.POSITIVE_INFINITY);
  // The screen shown at `at`: the last that began by then, found by halving.
  return (at) => {
    let low = 0;
    let high = shown.length - 1;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if ((shown[middle]?.at ?? 0) <= at) {
        low = middle;
      } else {
        high = middle - 1;
      }
    }
    return (shown[low] as { readonly screen: Screen }).screen;
  };
}
