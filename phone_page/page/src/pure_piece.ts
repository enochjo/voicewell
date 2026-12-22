// The Phone page's pure piece: every decision the page makes, as one function from what it shows and what just
// happened to what it shows next and what it does (CODING_STANDARDS.md, functional core, imperative shell).
// What arrives comes here as it was received, and what is sent leaves here finished, by the Phone link's browser
// half's rules.
import {
  type Arrival,
  answerTimingCheck,
  arrivalPath,
  audioFrame,
  type Bubble,
  type BubbleEnded,
  bubblesShown,
  buyOfferHeader,
  type ClosedAs,
  connectionAddress,
  type FromPhone,
  type FromPhoneOnText,
  googleIdTokenHeader,
  groupHeader,
  groupNameHeader,
  heard,
  inviteHeader,
  markHeader,
  type PhoneRecorder,
  readBecomeAMemberAnswer,
  readBuyAnswer,
  readDeleteAccountAnswer,
  readEndStartAnswer,
  readGroupsAnswer,
  readMakeGroupAnswer,
  readReceiptAnswer,
  readRefundAnswer,
  readSessionStart,
  readSignInState,
  readStartProgress,
  readToPhone,
  readToRecorder,
  type SessionLanguages,
  type SignedIn,
  type StartProgress,
  sessionAddressHeader,
  signInHeader,
  type ToPhone,
  type ToRecorder,
  tapToRecord,
  targetLanguageDeviceTags,
  targetLanguages,
} from "./phone_link";

/** One of the page's Phone connections, by name: its text connection, "text", or its audio connection, "audio". */
export type Connection = "text" | "audio";

/** @public
 * What the page shows, with what it keeps to do next. In a session, the session's part, with the Bubbles shown, is
 * kept apart from the recorder's part, so the Bubbles stay shown whatever the recorder does. Each kind is one of the
 * glossary's four Places at one step: Start is `start`; the session is `starting` to `in_session`, and `session_lost`;
 * You're invited is an `in_session` page not yet joined; Ended is `session_ended`.
 */
export type Place =
  // Start: a way to start a session for the Group the sign-in holds, speaking the Target language `speaks`, or none
  // yet. Why the last tap on Start session started none is its `problem`, else it is null.
  | { readonly kind: "start"; readonly speaks: string | null; readonly problem: Problem | null }
  // A session is starting, the Host speaking `speaks`, and the page waits for the Front desk's answer, its waiting
  // card filling at `pace` from the tap.
  | { readonly kind: "starting"; readonly speaks: string; readonly pace: StartUpPace }
  // The session the page keeps `mark` for is starting or live, and the page asks the Front desk how it is going until
  // it is sent in, speaking `speaks`, on the waiting card. A page opened from an Invite link keeps its invite as mark.
  | {
      readonly kind: "starting_up";
      readonly speaks: string | null;
      readonly mark: string;
      // The waiting card's stage once the Front desk has said, else null: as the start begins, filling at `pace`, or
      // empty while a page reopened with its mark waits to be told it.
      readonly stage: StartUpStage | null;
      readonly pace: StartUpPace | null;
      // Whether the Front desk said its mark is the Host mark; a page reopened with its mark doesn't know, so isn't.
      readonly hosting: boolean;
      // The session's Invite link, from the Front desk's first answer on.
      readonly inviting: Inviting | null;
      // Whether the Front desk has been silent long enough to say it can't be reached.
      readonly silent: boolean;
    }
  // The page has opened its Phone connection to the session at `sessionAddress` and waits to be told it is ready,
  // showing the same as starting; `inviting` as it was while starting up.
  | {
      readonly kind: "joining";
      readonly sessionAddress: string;
      // What the Host chose before starting; a Guest's page starts in it, its device's language, or in none.
      readonly speaks: string | null;
      // What a page sent in by the Front desk was sent in for.
      readonly mark: string | null;
      // The session's invite a Guest's page arrives with; the Host's, none.
      readonly invite: string | null;
      readonly inviting: Inviting | null;
      // Whether the Front desk said the session wasn't ready yet, as an early Guest's page has.
      readonly waited: boolean;
      // The pace its waiting card went on filling at, sent in from the start-up; null for a page that wasn't.
      readonly pace: StartUpPace | null;
    }
  // The session has ended for everyone, and shows nothing more of it. The Host's page, which `hosted` it, shows its
  // Receipt once handed over, folded until tapped, and offers to start another, speaking `speaks`; a Guest's page, `hosted` null, still
  // offers its Account's `membership` of the session's Group. An early Guest's page whose session never started says
  // why: `notStarted`, else null.
  | {
      readonly kind: "session_ended";
      readonly speaks: string | null;
      readonly hosted: { readonly receipt: Receipt | null; readonly unfolded: boolean } | null;
      readonly membership: Membership | null;
      readonly notStarted: "ended" | "failed" | null;
    }
  // The page is in the session of the Group named `groupName`, its audio connection opening at `audioAddress`,
  // speaking `speaks` among the session's `sourceLanguages`, with how many Phones are `here`, its `inviting` link.
  | {
      readonly kind: "in_session";
      readonly audioAddress: string;
      readonly groupName: string;
      // The Host's page's Session address and the invite that lets a Guest's Phone in; a Guest's page hosts nothing.
      readonly hosting: { readonly sessionAddress: string; readonly invite: string } | null;
      // The Bubbles it was sent, as the Phone link shows them, its feed's `notes` among them, beside its recorder's
      // part; nothing of the lines it is sent shows.
      readonly bubbles: readonly Bubble[];
      // The Voice name last told for each voice.
      readonly names: ReadonlyMap<number, string>;
      // The Bubbles shown as the session began correcting who said what, while it is; else null.
      readonly correcting: readonly Bubble[] | null;
      // Each Bubble a correction changed in the last 2 seconds, by its id, with what it changed and the number of the
      // last correction that changed it, of the `corrections` told so far.
      readonly justCorrected: ReadonlyMap<number, JustCorrected>;
      readonly corrections: number;
      readonly recorder: RecorderPart;
      readonly speaks: string | null;
      // Until joined, a Guest's page shows You're invited, its My language row and Join; an early Guest's waits on the
      // waiting card's Join, its recorder "waiting".
      readonly joined: boolean;
      readonly sourceLanguages: readonly string[];
      readonly here: number;
      readonly notes: readonly Note[];
      // While someone names a voice, and until the naming card has shrunk away; else null.
      readonly naming: Naming | null;
      readonly mark: string | null;
      readonly inviting: Inviting | null;
      // A Guest's page's offer to make its Account a Member of the session's Group; the Host's offers nothing.
      readonly membership: Membership | null;
      // Its way back in after its connection dropped, everything it shows staying meanwhile; null while it is connected.
      readonly reconnecting: Reconnecting | null;
    }
  // The page's Phone connection closed as `closed` and the page can't go on in its session: it stays on the session,
  // showing the `feed` it had, or none if it was never let in, and says why at the feed's end with a way back in. It
  // keeps what it needs to ask the Front desk again: its `mark`, if any, whether it was `hosting`, and its `inviting`.
  | {
      readonly kind: "session_lost";
      readonly speaks: string | null;
      readonly closed: ClosedAs;
      readonly feed: PlaceOf<"in_session"> | null;
      readonly mark: string | null;
      readonly hosting: boolean;
      readonly inviting: Inviting | null;
    };

/** @public The places of kind `Kind`, with what each of those keeps. */
export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

// A Voice name given at this Phone, as the session is told it.
type NameVoice = Extract<FromPhoneOnText, { readonly kind: "name_voice" }>;

/**
 * How far a page whose connection dropped has got back into its session, by itself; the Voice names given while it has
 * no connection are its `namesToTell` once let in.
 */
export type Reconnecting =
  // It asks the Front desk, keeping `mark`, for its way back in.
  | { readonly kind: "asking"; readonly mark: string; readonly namesToTell: readonly NameVoice[] }
  // It has opened its text connection to the session at `sessionAddress` and waits to be let in.
  | { readonly kind: "connecting"; readonly sessionAddress: string; readonly namesToTell: readonly NameVoice[] }
  // Let in, it gathers the Bubbles the session sends again, `resent`, showing those it had until all have come.
  | { readonly kind: "catching_up"; readonly resent: readonly (Bubble | BubbleEnded)[] };

/**
 * The session's Invite link, as a page shows it: the Session address and the `invite` it carries, which lets any Phone
 * in as a Guest's while the session starts or runs. Once Copy link has copied it, it is `copied` for a moment.
 */
export interface Inviting {
  readonly sessionAddress: string;
  readonly invite: string;
  readonly copied: boolean;
}

/** The session a Guest's page is in, shown by its Session address and the invite it arrived with. */
export interface GuestOf {
  readonly sessionAddress: string;
  readonly invite: string;
}

/**
 * Becoming a Member of the session's Group, from a Guest's page in the session it is `of`: offered; asked of the Front
 * desk, signed in with `signInMark`; refused, `why` in words, so it may be asked again; or done, a Member of the Group
 * named `name`.
 */
export type Membership =
  | { readonly kind: "offered"; readonly of: GuestOf }
  | { readonly kind: "asking"; readonly of: GuestOf; readonly signInMark: string }
  | { readonly kind: "refused"; readonly of: GuestOf; readonly why: string }
  | { readonly kind: "member"; readonly of: GuestOf; readonly name: string };

/**
 * A Voice being named: the `bubble` whose circle was tapped, as it was when tapped; and, once the naming card is
 * closing, the name it `saves`, null for none.
 */
export type Naming =
  | { readonly kind: "open"; readonly bubble: Bubble }
  | { readonly kind: "closing"; readonly bubble: Bubble; readonly saves: string | null };

/** Why a tap on Start session started none: it couldn't start, `why` in words; or something was still missing, which
 * Start says for as long as it is. */
export type Problem = { readonly kind: "failed"; readonly why: string } | { readonly kind: "missing" };

/** One Group the Host may start a session for: its permanent `id` and its `name`. */
export interface GroupShown {
  readonly id: string;
  readonly name: string;
}

/** How far a start has got: the GPU isn't running yet, or its session is setting up. */
export type StartUpStage = { readonly kind: "getting_a_gpu" } | { readonly kind: "setting_up" };

/** The pace the waiting card fills at: from when the start-up began, `since`, by the page's own clock in seconds, over
 * the `expectedSeconds` the Front desk expects it to take. */
export interface StartUpPace {
  readonly since: number;
  readonly expectedSeconds: number;
}

/** @public
 * The one menu, on every place, as shown: only its button, "closed"; grown into its "rows"; or at one row's own page.
 */
export type Menu = "closed" | "rows" | MenuPage;

/** @public
 * A row's own page: the session's My language, Invite people, Become a Member, a Guest's, and End session; or the
 * Account's Credits, with their history, Buy Credits, Receipts, Refund and Delete Account. End session, Refund and
 * Delete Account can't be undone, so each page asks to confirm.
 */
export type MenuPage =
  | "my_language"
  | "invite_people"
  | "become_member"
  | "end_session"
  | "credits"
  | "buy_credits"
  | "receipts"
  | "refund"
  | "delete_account";

/** @public
 * What is open over the page, one thing at most: nothing, "closed"; the menu; or a pop-up a place's own row opens:
 * Start's Groups or its New Group form, or the My language of Start and You're invited.
 */
export type PopUpOpen = Menu | PlacePopUp;

/** A pop-up a place's own row opens. */
export type PlacePopUp = "group" | "new_group" | "place_language";

/** One row the menu offers: one that opens its own page, Mic, switched on and off in place, or Sign out. */
export type MenuRow = MenuPage | "mic" | "sign_out";

/**
 * One row as the menu shows it: its words, what it is set to, if anything, what shows at its end, an arrow to the
 * page it opens or a switch on or off, and whether it is red, as what can't be undone is.
 */
export interface MenuRowShown {
  readonly row: MenuRow;
  readonly label: string;
  readonly value: string | null;
  readonly end: "opens" | "on" | "off" | null;
  readonly danger: boolean;
}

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
  // The session is ready and waits for the first tap on the waiting card, the Host's Start session or an early Guest's
  // Join, which starts the mic: iPhone lets a page use the mic only after a tap.
  | { readonly kind: "waiting" }
  // The session is ready, its mic off, with Mic in the menu to record.
  | { readonly kind: "ready" }
  // The person tapped to record, and the page waits for the mic and the audio connection to open.
  | { readonly kind: "record_starting" }
  // The mic was on as the page's connection dropped, or was turned on since: it comes on by itself, with no tap, once
  // the page is back in its session.
  | { readonly kind: "resuming" }
  // The phone wouldn't open the mic without a tap, so a button offers it.
  | { readonly kind: "refused" }
  // The Phone records, its Phone recorder held to its duties as the Phone link states them.
  | { readonly kind: "recording"; readonly recorder: PhoneRecorder };

/** An ask of the Front desk that got no answer: the `headers` it was made with. */
interface Unanswered {
  readonly headers: Readonly<Record<string, string>>;
}

/** What the Front desk answered an ask made with `headers`: its `text`, as received. */
interface Answer extends Unanswered {
  readonly text: string;
}

/** @public Something that happened to the page. */
export type Happening =
  // The person tapped Start session, on a page signed in with `signInMark`, or null when signed out, for `group`, the
  // one its sign-in holds, or null for none yet, when the page's own clock read `at`. startTapped gives it.
  | {
      readonly kind: "start_tapped";
      readonly signInMark: string | null;
      readonly group: GroupShown | null;
      readonly at: number;
    }
  // The person chose `language` as My language, one of the Target languages by its code, on the grid or in the menu.
  | { readonly kind: "speaks_chosen"; readonly language: string }
  // A Guest tapped Join on You're invited, speaking the language chosen, which joins and starts the mic.
  | { readonly kind: "join_tapped" }
  // The person tapped Try again on a session the page lost.
  | { readonly kind: "back_in_tapped" }
  // The Front desk answered the page's ask to start a session with `text`, as received.
  | { readonly kind: "front_desk_answered"; readonly text: string }
  // The page's ask to start a session got no answer, such as when the Phone lost its connection.
  | { readonly kind: "front_desk_unreached" }
  // The Front desk answered the page's ask of how its start is going with `text`, as received, when the page's own
  // clock read `at`.
  | { readonly kind: "progress_answered"; readonly text: string; readonly at: number }
  // The page's ask of how its start is going got no answer.
  | { readonly kind: "progress_unreached" }
  // The time has come to say so if the Front desk has yet to answer how the start is going.
  | StillUnanswered
  // `text` arrived on the page's text connection, as received.
  | { readonly kind: "message_arrived"; readonly text: string }
  // The person tapped the waiting card's Start session, or an early Guest its Join, to record.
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
  // What the correction numbered `correction` changed has shown as just corrected for its time.
  | { readonly kind: "just_corrected_over"; readonly correction: number }
  // The person tapped the Voice circle beside the Bubble numbered `bubble`, one the page shows, to name its Voice.
  | { readonly kind: "circle_tapped"; readonly bubble: number }
  // The person tapped Save on the naming card, with `name` typed in its text box, as typed.
  | { readonly kind: "name_saved"; readonly name: string }
  // The person closed the naming card without saving, tapping beside it.
  | { readonly kind: "naming_closed" }
  // The naming card, closing, has shrunk back into the circle it grew from.
  | { readonly kind: "naming_gone" }
  // The person tapped Mic in the menu, to record, or to stop.
  | { readonly kind: "mic_tapped" }
  // The Host confirmed, on End session's own page, that the session ends for everyone.
  | { readonly kind: "end_confirmed" }
  // The Front desk answered the Host's ask to end the session while it starts, or didn't.
  | ({ readonly kind: "start_end_answered" } & Answer)
  | ({ readonly kind: "start_end_unreached" } & Unanswered)
  // The Front desk answered the Host's ask for its ended session's Receipt, or didn't.
  | ({ readonly kind: "receipt_answered" } & Answer)
  | ({ readonly kind: "receipt_unreached" } & Unanswered)
  // The person tapped the Receipt on the Host's Ended, which unfolds it, or folds it again.
  | { readonly kind: "receipt_tapped" }
  // The person tapped Copy link, to copy the Invite link, `link`.
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  // The person tapped Share link, to share the Invite link, `link`.
  | { readonly kind: "share_link_tapped"; readonly link: string }
  // The Invite link was copied.
  | { readonly kind: "link_copied" }
  // Copied has shown for its time.
  | { readonly kind: "copied_over" }
  // A Guest, signed in with `signInMark`, tapped to become a Member of the session's Group.
  | { readonly kind: "become_member_tapped"; readonly signInMark: string }
  // The Front desk answered the page's ask to become a Member, or didn't.
  | ({ readonly kind: "membership_answered" } & Answer)
  | ({ readonly kind: "membership_unreached" } & Unanswered)
  // The page's sign-in is over, as when the person signed out.
  | { readonly kind: "signed_out" };

/** @public
 * One ask of the Front desk, however it is made: after `after` seconds, with `headers`. Unanswered `within` seconds of
 * being made, it is given up and comes back as unreached.
 */
export interface Ask {
  readonly after: number;
  readonly within: number;
  readonly headers: Readonly<Record<string, string>>;
}

/** Once its seconds are over, comes back as still_unanswered, to the start or the sign-in, whichever `asked`. */
interface AwaitSilence {
  readonly kind: "unanswered_in";
  readonly asked: "start" | "sign_in";
  readonly seconds: number;
}
interface StillUnanswered {
  readonly kind: "still_unanswered";
}

/** @public Something the page does. */
export type Effect =
  // Keep `kept`, the Group and My language of this start, in the browser's own storage, so Start offers them next time.
  | { readonly kind: "keep_start"; readonly kept: string }
  // Ask the Front desk to start a session, where the Phone link's startSession says; its answer comes back as
  // front_desk_answered, or front_desk_unreached.
  | ({ readonly kind: "start_session" } & Ask)
  // Keep `mark`, the mark that gets this Phone back into the session it started or joined, in the browser's own
  // storage, in place of any kept before.
  | { readonly kind: "keep_mark"; readonly mark: string }
  // Ask the Front desk how the start is going, where the Phone link's startProgress says; its answer comes back as
  // progress_answered, or progress_unreached.
  | ({ readonly kind: "ask_progress" } & Ask)
  | AwaitSilence
  // Ask the Front desk to end the session while it starts, where the Phone link's endStart says; its answer comes back
  // as start_end_answered, or start_end_unreached.
  | ({ readonly kind: "end_start" } & Ask)
  // Ask the Front desk for the ended session's Receipt, where the Phone link's sessionReceipt says; its answer comes
  // back as receipt_answered, or receipt_unreached.
  | ({ readonly kind: "ask_receipt" } & Ask)
  // Open the Phone connection `connection` at `address`; each message on it comes back as message_arrived, and its
  // close as connection_closed. Not open `within` seconds, it is closed as dropped.
  | { readonly kind: "connect"; readonly connection: "text"; readonly within: number; readonly address: string }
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
  // Let go of the Phone connection `connection`, open or opening, and, for the audio connection, the mic; nothing more
  // comes back from it.
  | { readonly kind: "let_go"; readonly connection: Connection }
  // After `seconds`, come back as just_corrected_over for the correction numbered `correction`.
  | { readonly kind: "just_corrected_for"; readonly seconds: number; readonly correction: number }
  // Copy `text` for pasting anywhere; once copied, come back as link_copied. A page that may not copy does nothing.
  | { readonly kind: "copy"; readonly text: string }
  // Open the phone's share sheet with `link`; nothing comes back, as closing it unshared is no failure. A page that
  // may not share does nothing.
  | { readonly kind: "share"; readonly link: string }
  // After `seconds`, come back as copied_over.
  | { readonly kind: "copied_for"; readonly seconds: number }
  // Ask the Front desk to become a Member, where the Phone link's becomeAMember says; its answer comes back as
  // membership_answered, or membership_unreached.
  | ({ readonly kind: "ask_membership" } & Ask);

/** @public What the page shows next, and what it does, in this order. */
export interface Step {
  readonly place: Place;
  readonly effects: readonly Effect[];
}

/** @public
 * What the page does on opening at `pageAddress`: from an Invite link, it asks how the session goes, as a Guest's;
 * keeping `keptMark`, it asks to get back in; else it offers Start, speaking `keptStart`'s, else `deviceLanguages`'.
 */
export function opened(
  pageAddress: string,
  deviceLanguages: readonly string[] = [],
  keptMark: string | null = null,
  keptStart: string | null = null,
): Step {
  const address = new URL(pageAddress);
  const speaks = readKept(keptStart).speaks ?? readableOf(deviceLanguages);
  const hidden = new URLSearchParams(address.hash.slice(1));
  const sessionAddress = hidden.get(SESSION_ADDRESS);
  const invite = hidden.get(INVITE);
  if (sessionAddress !== null && invite !== null) {
    return startingUp(speaks, invite, 0, false, { sessionAddress, invite, copied: false });
  }
  if (keptMark !== null) {
    return startingUp(speaks, keptMark, 0, false, null);
  }
  return { place: { kind: "start", speaks, problem: null }, effects: [] };
}

/** @public Where the reader last docked the menu button: the side and how far down, in CSS pixels. */
export interface MenuPlace {
  readonly side: "left" | "right";
  readonly y: number;
}

/** The menu button's place as `kept` by keptMenuPlace, or null for none, as from an older page or none kept. */
export function readMenuPlace(kept: string | null): MenuPlace | null {
  let read: unknown;
  try {
    read = JSON.parse(kept ?? "null");
  } catch {
    return null;
  }
  const { side, y } = (typeof read === "object" && read !== null ? read : {}) as Record<string, unknown>;
  return (side === "left" || side === "right") && typeof y === "number" ? { side, y } : null;
}

/** `place` as the browser's own storage keeps it, for readMenuPlace. */
export function keptMenuPlace(place: MenuPlace): string {
  return JSON.stringify(place);
}

/** What the phone keeps of a start: its Group and My language, each null for none. */
interface Kept {
  readonly group: GroupShown | null;
  readonly speaks: string | null;
}

// `kept` as keep_start kept it; anything else, as from an older page, is taken as nothing kept.
function readKept(kept: string | null): Kept {
  let read: unknown;
  try {
    read = JSON.parse(kept ?? "null");
  } catch {
    read = null;
  }
  const { group, speaks } = (typeof read === "object" && read !== null ? read : {}) as Record<string, unknown>;
  const isGroup =
    typeof group === "object" &&
    group !== null &&
    typeof (group as Record<string, unknown>).id === "string" &&
    typeof (group as Record<string, unknown>).name === "string";
  return {
    group: isGroup ? { id: (group as GroupShown).id, name: (group as GroupShown).name } : null,
    speaks: typeof speaks === "string" && speaks in targetLanguages ? speaks : null,
  };
}

// The page asks how the start it keeps `mark` for is going in `after` seconds, showing no waiting card until answered.
function startingUp(
  speaks: string | null,
  mark: string,
  after: number,
  hosting: boolean,
  inviting: Inviting | null,
  pace: StartUpPace | null = null,
): Step {
  return {
    place: { kind: "starting_up", speaks, mark, stage: null, pace, hosting, inviting, silent: false },
    effects: [askingProgress(mark, after), awaitingSilence("start", after)],
  };
}

function askingProgress(mark: string, after: number): Effect {
  return { kind: "ask_progress", ...asked({ [markHeader]: mark }, after) };
}

// The names an Invite link gives, in its hidden part, the Session address and the invite by.
const SESSION_ADDRESS = "session_address";
const INVITE = "invite";

/** @public
 * The Invite link the page shows, for the Phone page opened at `pageAddress`, from the Front desk's first answer on;
 * any Phone that opens it joins the session as a Guest's. Null on a page with no invite to give.
 */
export function inviteShown(place: Place, pageAddress: string): string | null {
  const to = invitingOf(place);
  if (to === null) {
    return null;
  }
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [SESSION_ADDRESS]: to.sessionAddress, [INVITE]: to.invite }).toString();
  return link.toString();
}

// The Invite link `place` invites others with, once it knows it; none away from a session.
function invitingOf(place: Place): Inviting | null {
  return place.kind === "starting_up" || place.kind === "joining" || place.kind === "in_session"
    ? place.inviting
    : null;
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

/** @public
 * What the page shows and does after `happening`, while it shows `place`; the same inputs always give the same step.
 * A happening that can't come on the place shown, such as a tap to record before the session is ready, throws.
 */
export function next(place: Place, happening: Happening): Step {
  switch (happening.kind) {
    case "start_tapped": {
      if (place.kind !== "start" && place.kind !== "session_ended") {
        throw new Error(`The person tapped Start session while showing ${place.kind}`);
      }
      const { signInMark, group } = happening;
      if (signInMark === null || group === null || place.speaks === null) {
        return { place: { kind: "start", speaks: place.speaks, problem: { kind: "missing" } }, effects: [] };
      }
      const starting = startingFor(group.id, signInMark, place.speaks, happening.at);
      return {
        place: starting.place,
        effects: [{ kind: "keep_start", kept: JSON.stringify({ group, speaks: place.speaks }) }, ...starting.effects],
      };
    }
    case "front_desk_answered": {
      assertShowing(place, "starting");
      // An answer the page can't read, such as an error page from on the way, is taken as no answer.
      const answer = readSessionStart(happening.text);
      switch (answer?.kind) {
        case undefined:
          return failed(unreached, place.speaks);
        case "starting":
          return afterStarting(
            answer.mark,
            place.speaks,
            answer.hosting,
            { sessionAddress: answer.session_address, invite: answer.invite, copied: false },
            place.pace,
          );
        case "all_rooms_busy":
          return failed(allRoomsBusy, place.speaks);
        case "start_failed":
          return failed(answer.why, place.speaks);
      }
      break;
    }
    case "front_desk_unreached":
      assertShowing(place, "starting");
      return failed(unreached, place.speaks);
    case "progress_answered": {
      if (place.kind === "in_session" && place.reconnecting?.kind === "asking") {
        return afterWayInAnswered(place, place.reconnecting, readStartProgress(happening.text));
      }
      // The start may have been ended since.
      if (place.kind !== "starting_up") {
        return unchanged(place);
      }
      const answer = readStartProgress(happening.text);
      // One the page can't read, such as an error page from on the way, is asked again, as is one never answered.
      return answer === undefined ? askedAgain(place) : afterProgress(place, answer, happening.at);
    }
    case "progress_unreached":
      if (place.kind === "in_session" && place.reconnecting?.kind === "asking") {
        return afterWayInAnswered(place, place.reconnecting, undefined);
      }
      if (place.kind !== "starting_up") {
        return unchanged(place);
      }
      return askedAgain(place);
    case "still_unanswered":
      return place.kind === "starting_up" ? { place: { ...place, silent: true }, effects: [] } : unchanged(place);
    case "speaks_chosen":
      return afterChoosing(place, happening.language);
    case "back_in_tapped":
      assertShowing(place, "session_lost");
      return place.mark === null
        ? { place: { kind: "start", speaks: place.speaks, problem: null }, effects: [] }
        : startingUp(place.speaks, place.mark, 0, place.hosting, place.inviting);
    case "join_tapped":
      assertShowing(place, "in_session");
      if (place.speaks === null) {
        return unchanged(place);
      }
      // The Host's page, joined, waits for Start session as it would had it been joined at once.
      if (place.hosting !== null) {
        return {
          place: { ...place, joined: true, recorder: { kind: "waiting" } },
          effects: speakingOn(place, place.speaks),
        };
      }
      return joinedRecording(place, place.speaks);
    case "message_arrived": {
      const message = readToPhone(happening.text);
      return message === undefined ? unchanged(place) : afterTold(place, message);
    }
    case "record_tapped":
      assertShowing(place, "in_session");
      if (place.recorder.kind !== "waiting" && place.recorder.kind !== "ready" && place.recorder.kind !== "refused") {
        throw new Error(`The person tapped to record while the recorder was ${place.recorder.kind}`);
      }
      // An early Guest's Join joins as it records.
      if (!place.joined && place.speaks !== null) {
        return joinedRecording(place, place.speaks);
      }
      return startRecording(place);
    case "recorder_started": {
      assertRecorder(place, "record_starting", "resuming");
      const { recorder, message } = tapToRecord(happening.rate, happening.at);
      return {
        place: { ...place, recorder: { kind: "recording", recorder } },
        effects: [
          { kind: "tell_session", connection: "audio", message },
          { kind: "keep_recording", connection: "audio" },
        ],
      };
    }
    case "recorder_message_arrived": {
      const message = readToRecorder(happening.text);
      if (message === undefined) {
        return unchanged(place);
      }
      assertRecorder(place, "recording");
      return afterRecorderTold(place, message, happening.at);
    }
    case "recorder_failed":
      assertRecorder(place, "record_starting", "resuming");
      return {
        place: { ...place, recorder: { kind: place.recorder.kind === "resuming" ? "refused" : "ready" } },
        effects: [],
      };
    case "mic_heard": {
      assertRecorder(place, "recording");
      const { recorder, firstSample } = heard(place.recorder.recorder, happening.samples.length);
      return {
        place: { ...place, recorder: { kind: "recording", recorder } },
        effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(firstSample, happening.samples) }],
      };
    }
    case "connection_closed":
      return afterClosed(place, happening.connection, happening.closed);
    case "just_corrected_over": {
      // The session may have been lost since.
      if (place.kind !== "in_session") {
        return unchanged(place);
      }
      const justCorrected = new Map(
        [...place.justCorrected].filter(([, corrected]) => corrected.correction !== happening.correction),
      );
      return { place: { ...place, justCorrected }, effects: [] };
    }
    case "circle_tapped": {
      assertShowing(place, "in_session");
      // A Bubble with no voice yet has no one to name.
      const bubble = place.bubbles.find(({ id, voice }) => id === happening.bubble && voice !== 0);
      return bubble === undefined
        ? unchanged(place)
        : { place: { ...place, naming: { kind: "open", bubble } }, effects: [] };
    }
    case "name_saved": {
      const name = happening.name.trim();
      return name === "" ? unchanged(place) : namingClosing(place, name);
    }
    case "naming_closed":
      return namingClosing(place, null);
    case "naming_gone": {
      // The session may have ended, or been lost, as the card shrank.
      if (place.kind !== "in_session" || place.naming?.kind !== "closing") {
        return unchanged(place);
      }
      const { bubble, saves } = place.naming;
      const closed = { ...place, naming: null };
      if (saves === null) {
        return { place: closed, effects: [] };
      }
      const name: NameVoice = { kind: "name_voice", voice: bubble.voice, name: saves };
      const { reconnecting } = place;
      // The name shows once the session tells every Phone, this one too.
      return reconnecting === null || reconnecting.kind === "catching_up"
        ? { place: closed, effects: [{ kind: "tell_session", connection: "text", message: name }] }
        : {
            place: { ...closed, reconnecting: { ...reconnecting, namesToTell: [...reconnecting.namesToTell, name] } },
            effects: [],
          };
    }
    case "mic_tapped":
      assertShowing(place, "in_session");
      return afterMic(place);
    // In a session, the page shows it has ended once the session tells every Phone, this one too. While it starts, or
    // the page has no connection to it, the Front desk stops it, and its billing, and the page shows Ended at once.
    case "end_confirmed": {
      if (place.kind === "in_session" && connected(place)) {
        return {
          place,
          effects: [{ kind: "tell_session", connection: "text", message: { kind: "end_session" } }],
        };
      }
      const mark = place.kind === "in_session" && place.hosting !== null ? place.mark : startHostedBy(place);
      if (mark === null) {
        throw new Error(`The page got End session while showing ${place.kind}, which isn't the Host's`);
      }
      return {
        place: {
          kind: "session_ended",
          speaks: place.speaks,
          hosted: { receipt: null, unfolded: false },
          membership: null,
          notStarted: null,
        },
        effects: [
          ...(place.kind === "starting_up" ? [] : [{ kind: "let_go", connection: "text" } as const]),
          endingStart({ [markHeader]: mark }, 0),
          askingReceipt({ [markHeader]: mark }, 0),
        ],
      };
    }
    // Ended shows whatever the answer, which only says the start is ending; one not reached is asked again, so the
    // start's billing stops.
    case "start_end_answered":
      return readEndStartAnswer(happening.text) === undefined
        ? { place, effects: [endingStart(happening.headers, ASKED_AGAIN_AFTER)] }
        : unchanged(place);
    case "start_end_unreached":
      return { place, effects: [endingStart(happening.headers, ASKED_AGAIN_AFTER)] };
    // Ended shows this session's Receipt once the Front desk has kept it, up to a minute after the end, so until then
    // it is asked again; an answer arriving once Ended has moved on asks no more.
    case "receipt_answered":
    case "receipt_unreached": {
      if (place.kind !== "session_ended" || place.hosted === null) {
        return unchanged(place);
      }
      const answer = happening.kind === "receipt_answered" ? readReceiptAnswer(happening.text) : undefined;
      return answer?.kind === "receipt_kept"
        ? { place: { ...place, hosted: { ...place.hosted, receipt: answer.receipt } }, effects: [] }
        : { place, effects: [askingReceipt(happening.headers, ASKED_AGAIN_AFTER)] };
    }
    case "receipt_tapped": {
      assertShowing(place, "session_ended");
      const { hosted } = place;
      return hosted === null
        ? unchanged(place)
        : { place: { ...place, hosted: { ...hosted, unfolded: !hosted.unfolded } }, effects: [] };
    }
    case "copy_link_tapped":
      if (invitingOf(place) === null) {
        throw new Error(`The person tapped Copy link while showing ${place.kind}, with no Invite link`);
      }
      return { place, effects: [{ kind: "copy", text: happening.link }] };
    case "share_link_tapped":
      if (invitingOf(place) === null) {
        throw new Error(`The person tapped Share link while showing ${place.kind}, with no Invite link`);
      }
      return { place, effects: [{ kind: "share", link: happening.link }] };
    // The session may have ended since.
    case "link_copied": {
      const copied = withCopied(place, true);
      return copied === null ? unchanged(place) : { place: copied, effects: [{ kind: "copied_for", seconds: 2 }] };
    }
    case "copied_over":
      return { place: withCopied(place, false) ?? place, effects: [] };
    case "become_member_tapped": {
      if (place.kind !== "in_session" && place.kind !== "session_ended") {
        throw new Error(`The page got a happening for Become a Member while showing ${place.kind}`);
      }
      const membership = place.membership;
      if (membership === null || (membership.kind !== "offered" && membership.kind !== "refused")) {
        return unchanged(place);
      }
      return {
        place: { ...place, membership: { kind: "asking", of: membership.of, signInMark: happening.signInMark } },
        effects: [
          {
            kind: "ask_membership",
            ...asked({
              [signInHeader]: happening.signInMark,
              [sessionAddressHeader]: membership.of.sessionAddress,
              [inviteHeader]: membership.of.invite,
            }),
          },
        ],
      };
    }
    case "membership_answered":
    case "membership_unreached": {
      // The page may have been closed since, or the session have ended, when the answer is shown on Ended.
      if ((place.kind !== "in_session" && place.kind !== "session_ended") || place.membership?.kind !== "asking") {
        return unchanged(place);
      }
      const { of, signInMark } = place.membership;
      if (happening.headers[signInHeader] !== signInMark) {
        return unchanged(place);
      }
      const answer = happening.kind === "membership_answered" ? readBecomeAMemberAnswer(happening.text) : undefined;
      const membership: Membership =
        answer === undefined
          ? { kind: "refused", of, why: unreached }
          : answer.kind === "became_a_member"
            ? { kind: "member", of, name: answer.name }
            : { kind: "refused", of, why: answer.why };
      return { place: { ...place, membership }, effects: [] };
    }
    // Whoever signs in next is told nothing of the last one's start, nor of their Account's membership, offered anew.
    case "signed_out":
      if (place.kind === "start") {
        return { place: { ...place, problem: null }, effects: [] };
      }
      return "membership" in place && place.membership !== null
        ? { place: { ...place, membership: { kind: "offered", of: place.membership.of } }, effects: [] }
        : unchanged(place);
  }
}

/** @public
 * What Become a Member's own page on `place` shows, in words: the offer, with a way to sign in or to join; that it is
 * joining; why it was refused, with a way to try again; or that the Guest is a Member now. Null on the Host's page.
 */
export function membershipShown(place: {
  readonly membership: Membership | null;
}): { readonly kind: Membership["kind"]; readonly text: string } | null {
  const membership = place.membership;
  switch (membership?.kind) {
    case undefined:
      return null;
    case "offered":
      return {
        kind: "offered",
        text: "Join this Group with Google to host its sessions too. Your voice is recognised either way.",
      };
    case "asking":
      return { kind: "asking", text: "Joining" };
    case "refused":
      return { kind: "refused", text: membership.why };
    case "member":
      return { kind: "member", text: `You're a Member of ${membership.name}. It's on your Start now.` };
  }
}

/** @public What Copy link on `place` says: that it copied, for a moment once it has. */
export function copyLinkLabel(place: Place): typeof WORDS.copyLink | typeof WORDS.copied {
  return invitingOf(place)?.copied === true ? WORDS.copied : WORDS.copyLink;
}

// `place` with its Invite link `copied` or not; null on a place with none.
function withCopied(place: Place, copied: boolean): Place | null {
  switch (place.kind) {
    case "starting_up":
    case "joining":
    case "in_session":
      return place.inviting === null ? null : { ...place, inviting: { ...place.inviting, copied } };
    case "start":
    case "starting":
    case "session_ended":
    case "session_lost":
      return null;
  }
}

/** @public
 * The title of `popUp`, open on `place` signed in as `signIn`: a row's own page's or pop-up's, else the menu's: in a
 * session its Group's name, which a page still waiting to be let in doesn't know yet, else the Account's.
 */
export function popUpTitle(place: Place, signIn: SignIn, popUp: PopUpOpen): string {
  const open = popUpOpenAt(place, signIn, popUp);
  switch (open) {
    case "closed":
    case "rows":
      return place.kind === "in_session" ? place.groupName : "Account";
    case "group":
      return WORDS.group;
    case "new_group":
      return WORDS.newGroup;
    case "place_language":
      return WORDS.myLanguage;
    case "end_session":
      return "End the session for everyone?";
    default:
      return ROW_LABELS[open];
  }
}

/** @public What End session's own page on `place` says ends: the start-up and its billing while waiting, else the
 * captions. */
export function endSessionLine(place: Place): string {
  return waitingShown(place, 0) === null
    ? "Captions stop on every phone."
    : "The start-up stops, and so does its billing. Anyone waiting is told the session has ended.";
}

/** @public The fixed words the page's places, pop-ups and menu show, each said once here. */
export const WORDS = {
  voicewell: "Voicewell",
  group: "Group",
  myLanguage: "My language",
  newGroup: "New Group",
  groupName: "Group name",
  makeGroup: "Make Group",
  findingGroups: "Finding your Groups",
  sessionCost: "This session cost",
  creditsLeft: "Credits left",
  receipt: "Receipt",
  noReceipts: "Each session you host leaves its Receipt here.",
  becomeMember: "Become a Member",
  endForEveryone: "End for everyone",
  cancel: "Cancel",
  refund: "Refund",
  deleteAccount: "Delete Account",
  deleteLine:
    "You leave your Groups, and your unused bought Credits go back to your card. A Group left with no Member is " +
    "deleted, with its voices.",
  whoIsThis: "Who is this?",
  theirName: "Their name",
  save: "Save",
  shareLink: "Share link",
  copyLink: "Copy link",
  copied: "Copied",
  invitePeople: "Invite people",
  startSession: "Start session",
  join: "Join",
  tryAgain: "Try again",
  reconnecting: "Connection lost. Reconnecting.",
  turnOnMic: "Turn on mic",
} as const;

// What each menu row says, which is also the title of the page it opens, but for End session's.
const ROW_LABELS: Readonly<Record<MenuRow, string>> = {
  my_language: WORDS.myLanguage,
  mic: "Mic",
  invite_people: WORDS.invitePeople,
  become_member: WORDS.becomeMember,
  end_session: "End session",
  credits: "Credits",
  buy_credits: "Buy Credits",
  receipts: "Receipts",
  refund: WORDS.refund,
  sign_out: "Sign out",
  delete_account: WORDS.deleteAccount,
};

/** @public
 * What the menu offers on `place`, signed in as `signIn`: the session's rows the place offers over the Account's
 * once signed in; offering none, one calm line instead, else null.
 */
export function menuRows(
  place: Place,
  signIn: SignIn,
): {
  readonly session: readonly MenuRowShown[];
  readonly account: readonly MenuRowShown[];
  readonly calm: string | null;
} {
  const session =
    place.kind === "in_session"
      ? place.joined
        ? sessionRows(place)
        : []
      : [
          ...(invitingOf(place) === null ? [] : [invitePeopleRow]),
          ...(startHostedBy(place) === null ? [] : [endSessionRow]),
        ];
  const account = signIn.kind === "signed_in" ? accountRows(signIn) : [];
  const calm =
    session.length > 0 || account.length > 0
      ? null
      : place.kind === "in_session"
        ? "The session's choices show here once you join."
        : "Your Credits and Receipts show here once you sign in.";
  return { session, account, calm };
}

// The menu row `row`, saying its label, opening its own page, with `more` where it differs.
function row(row: MenuRow, more: Partial<MenuRowShown> = {}): MenuRowShown {
  return { row, label: ROW_LABELS[row], value: null, end: "opens", danger: false, ...more };
}

function sessionRows(place: PlaceOf<"in_session">): readonly MenuRowShown[] {
  return [
    row("my_language", { value: place.speaks === null ? null : nameOf(place.speaks) }),
    row("mic", { end: ["recording", "resuming"].includes(place.recorder.kind) ? "on" : "off" }),
    ...(place.inviting === null ? [] : [invitePeopleRow]),
    ...(place.membership === null
      ? []
      : [row("become_member", { value: place.membership.kind === "member" ? "Member" : null })]),
    ...(place.hosting === null ? [] : [endSessionRow]),
  ];
}

// Invite people, offered to anyone with the session's Invite link, while it starts too.
const invitePeopleRow = row("invite_people");

// End session, offered the Host in a session, and while it starts.
const endSessionRow = row("end_session", { end: null, danger: true });

function accountRows(signIn: Extract<SignIn, { readonly kind: "signed_in" }>): readonly MenuRowShown[] {
  return [
    row("credits", { value: signIn.credits }),
    row("buy_credits"),
    row("receipts"),
    row("refund", { end: null, danger: true }),
    row("sign_out", { end: null }),
    row("delete_account", { end: null, danger: true }),
  ];
}

/** @public
 * What is open on `place`, signed in as `signIn`, while `popUp` is kept open: a menu page only while its row is offered,
 * else the menu's rows; a place's own pop-up only while its row is, else nothing. With no Groups, they are the New Group form.
 */
export function popUpOpenAt(place: Place, signIn: SignIn, popUp: PopUpOpen): PopUpOpen {
  const rowsOfStart = place.kind === "start" && signIn.kind === "signed_in";
  switch (popUp) {
    case "closed":
    case "rows":
      return popUp;
    case "group":
    case "new_group":
      return !rowsOfStart ? "closed" : signIn.groups?.length === 0 ? "new_group" : popUp;
    case "place_language":
      return rowsOfStart || (place.kind === "in_session" && invitedShown(place) !== null) ? popUp : "closed";
    case "my_language":
    case "invite_people":
    case "become_member":
    case "end_session":
    case "credits":
    case "buy_credits":
    case "receipts":
    case "refund":
    case "delete_account": {
      const { session, account } = menuRows(place, signIn);
      return [...session, ...account].some(({ row }) => row === popUp) ? popUp : "rows";
    }
  }
}

/** @public Something that happened to the menu or a pop-up. */
export type PopUpHappening =
  // The person tapped the menu's button, which opens the menu while closed and closes it while open.
  | { readonly kind: "menu_tapped" }
  // The person tapped `row`, one the menu offers.
  | { readonly kind: "menu_row_tapped"; readonly row: MenuRow }
  // The person tapped back, from a row's own page to the menu's rows.
  | { readonly kind: "menu_back_tapped" }
  // The Host confirmed, on End session's own page, that the session ends for everyone.
  | { readonly kind: "menu_end_confirmed" }
  // The person tapped Start's Group row.
  | { readonly kind: "group_row_tapped" }
  // The person tapped New Group, under the Groups.
  | { readonly kind: "new_group_tapped" }
  // The person chose `group`, one of the Account's.
  | { readonly kind: "group_chosen"; readonly group: GroupShown }
  // The person typed `name`, as typed, on the New Group form, to make a Group of that name.
  | { readonly kind: "group_named"; readonly name: string }
  // The person tapped the My language row on Start or You're invited.
  | { readonly kind: "language_row_tapped" }
  // The person chose `language`, by its code, wherever the languages are open.
  | { readonly kind: "language_chosen"; readonly language: string }
  // The person tapped the page around what is open, which closes it.
  | { readonly kind: "pop_up_left" };

/** What is open next, and what then happens to the page or to its sign-in, if anything. */
export interface PopUpStep {
  readonly popUp: PopUpOpen;
  readonly happening: Happening | null;
  readonly signInHappening: SignInHappening | null;
}

/** @public
 * What is open after `happening`, while `popUp` is: a row that opens something opens it; Mic records or stops. What is
 * chosen, made, confirmed or signed out of closes it, but a language chosen in the menu goes back to its rows.
 */
export function nextPopUp(popUp: PopUpOpen, happening: PopUpHappening): PopUpStep {
  const step = (popUp: PopUpOpen, then: Partial<PopUpStep> = {}): PopUpStep => ({
    popUp,
    happening: null,
    signInHappening: null,
    ...then,
  });
  switch (happening.kind) {
    case "menu_tapped":
      return step(popUp === "closed" ? "rows" : "closed");
    case "pop_up_left":
      return step("closed");
    case "menu_back_tapped":
      return step("rows");
    case "language_row_tapped":
      return step("place_language");
    case "language_chosen":
      return step(popUp === "my_language" ? "rows" : "closed", {
        happening: { kind: "speaks_chosen", language: happening.language },
      });
    case "group_row_tapped":
      return step("group", { signInHappening: happening });
    case "new_group_tapped":
      return step("new_group");
    case "group_chosen":
    case "group_named":
      return step("closed", { signInHappening: happening });
    case "menu_end_confirmed":
      return step("closed", { happening: { kind: "end_confirmed" } });
    case "menu_row_tapped":
      switch (happening.row) {
        case "mic":
          return step(popUp, { happening: { kind: "mic_tapped" } });
        case "sign_out":
          return step("closed", { signInHappening: { kind: "sign_out_tapped" } });
        case "my_language":
        case "invite_people":
        case "become_member":
        case "end_session":
        case "credits":
        case "buy_credits":
        case "receipts":
        case "delete_account":
          return step(happening.row);
        case "refund":
          return step("refund", { signInHappening: { kind: "refund_opened" } });
      }
  }
}

// The naming card on `place` closes, to save the name `saves`, or null for none; one closing already closes as it was.
function namingClosing(place: Place, saves: string | null): Step {
  assertShowing(place, "in_session");
  return place.naming?.kind === "open"
    ? { place: { ...place, naming: { kind: "closing", bubble: place.naming.bubble, saves } }, effects: [] }
    : unchanged(place);
}

// Mic was tapped on `place`: it records, or stops, letting go of the mic, or of its coming back on by itself. A tap
// while the mic is still opening for an earlier one waits for it.
function afterMic(place: PlaceOf<"in_session">): Step {
  switch (place.recorder.kind) {
    case "waiting":
    case "ready":
    case "refused":
      return startRecording(place);
    case "record_starting":
      return unchanged(place);
    case "resuming":
    case "recording":
      return {
        place: { ...place, recorder: { kind: "ready" } },
        effects: [{ kind: "let_go", connection: "audio" }],
      };
  }
}

// A Guest's page on `place` joins, telling the session it speaks `speaks`, and starts the mic: Join is the one tap.
function joinedRecording(place: PlaceOf<"in_session">, speaks: string): Step {
  const recording = startRecording({ ...place, joined: true });
  return { place: recording.place, effects: [...speakingOn(place, speaks), ...recording.effects] };
}

// Asking for the mic and the audio connection, on `place`, ready to record; with no connection, once it is back.
function startRecording(place: PlaceOf<"in_session">): Step {
  return connected(place)
    ? { place: { ...place, recorder: { kind: "record_starting" } }, effects: [openingMic(place.audioAddress)] }
    : { place: { ...place, recorder: { kind: "resuming" } }, effects: [] };
}

// Opening the mic, and the page's audio connection at `address`.
function openingMic(address: string): Effect {
  return { kind: "record", connection: "audio", mic: rawMic, address };
}

// Whether the page has a text connection to its session on `place`, to tell it anything.
function connected(place: PlaceOf<"in_session">): boolean {
  return place.reconnecting === null || place.reconnecting.kind === "catching_up";
}

/** @public
 * What the naming card on `place` shows, `open` or closing: who said the tapped Bubble, numbered `bubble`, its words in
 * the Target language, and the Voice's `name` its field starts on, if any; null while no one is naming a voice.
 */
export function namingCard(place: PlaceOf<"in_session">): {
  readonly open: boolean;
  readonly bubble: number;
  readonly who: string;
  readonly said: readonly string[];
  readonly name: string;
} | null {
  if (place.naming === null) {
    return null;
  }
  const { id, voice, translated, spoken } = place.naming.bubble;
  return {
    open: place.naming.kind === "open",
    bubble: id,
    who: voiceShown(place, voice),
    said: [...translated, ...spoken],
    name: place.names.get(voice) ?? "",
  };
}

/**
 * How a Bubble looks: plain; or for a moment after a correction changed it, its Voice name as just corrected; or else
 * the words the correction changed, by their place among its `translated` words and among its Partial words, `spoken`.
 */
export type BubbleLook =
  | { readonly kind: "plain" }
  | { readonly kind: "voice_corrected" }
  | { readonly kind: "words_corrected"; readonly translated: readonly number[]; readonly spoken: readonly number[] };

// What a correction changed of a Bubble: its Voice; or else the `words` it changed, each by its place among the
// Bubble's translated then Partial words.
type Change = { readonly kind: "voice" } | { readonly kind: "words"; readonly words: ReadonlyMap<number, string> };

type JustCorrected = { readonly correction: number; readonly change: Change };

/** @public How `bubble`, one of the Bubbles `place` shows, looks: what a correction changed of it, for a while after.
 */
export function bubbleLook(place: PlaceOf<"in_session">, bubble: Bubble): BubbleLook {
  const change = place.justCorrected.get(bubble.id)?.change;
  if (change === undefined) {
    return { kind: "plain" };
  }
  if (change.kind === "voice") {
    return { kind: "voice_corrected" };
  }
  // A word stays marked only while it still shows where it did: one that took its place since, as its translation
  // does, isn't the correction's.
  const marked = (words: readonly string[], from: number) =>
    words.flatMap((word, index) => (change.words.get(from + index) === word ? [index] : []));
  const translated = marked(bubble.translated, 0);
  const spoken = marked(bubble.spoken, bubble.translated.length);
  return translated.length + spoken.length === 0 ? { kind: "plain" } : { kind: "words_corrected", translated, spoken };
}

// What the correction changed of the Bubble `before`, shown as `after` now: its Voice, else the words it shows that
// `before` didn't, in order, not those that only moved along; null for nothing.
function changeMade(before: Bubble, after: Bubble): Change | null {
  if (before.voice !== after.voice) {
    return { kind: "voice" };
  }
  const was = [...before.translated, ...before.spoken];
  const now = [...after.translated, ...after.spoken];
  const kept = Array.from({ length: was.length + 1 }, () => new Array<number>(now.length + 1).fill(0));
  for (let i = was.length - 1; i >= 0; i--) {
    for (let j = now.length - 1; j >= 0; j--) {
      kept[i]![j] = was[i] === now[j] ? kept[i + 1]![j + 1]! + 1 : Math.max(kept[i + 1]![j]!, kept[i]![j + 1]!);
    }
  }
  const words = new Map<number, string>();
  for (let i = 0, j = 0; j < now.length; ) {
    if (i < was.length && was[i] === now[j]) {
      i++;
      j++;
    } else if (i < was.length && kept[i + 1]![j]! >= kept[i]![j + 1]!) {
      i++;
    } else {
      words.set(j, now[j]!);
      j++;
    }
  }
  return words.size === 0 ? null : { kind: "words", words };
}

/** @public The Speaking cue `bubble` shows after its words while more of them may still show; null while it shows none.
 */
export function speakingCue(bubble: Bubble): string | null {
  return bubble.speaking ? "• • •" : null;
}

/** @public
 * The words `bubble` shows in its Target language, each run marked with its word kind: its Final words, then its
 * Partial words, which may still change; a run with no words is left out.
 */
export function wordsShown(
  bubble: Bubble,
): readonly { readonly kind: "final" | "partial"; readonly words: readonly string[] }[] {
  return [
    { kind: "final" as const, words: bubble.translated },
    { kind: "partial" as const, words: bubble.spoken },
  ].filter((run) => run.words.length > 0);
}

// How many Speaker colours there are; past this many Voices they repeat, and the Voice names tell people apart.
const SPEAKER_COLOURS = 6;

/** @public
 * The Speaker colour, 1 to 6, of the Voice numbered `voice`: the same for each of its Bubbles, so a Bubble moved to
 * another Voice, or a Voice merged into another, takes that Voice's colour. Null for 0, a line with no voice yet.
 */
export function speakerColour(voice: number): number | null {
  return voice === 0 ? null : ((voice - 1) % SPEAKER_COLOURS) + 1;
}

/**
 * The words heard behind `bubble`'s translation, which it shows in small text beneath it, or null for none, as for a
 * Bubble read as heard.
 */
export function wordsBeneath(bubble: Bubble): readonly string[] | null {
  return bubble.heard.length === 0 ? null : bubble.heard;
}

/**
 * Who `place` shows said a Bubble of the Voice numbered `voice`: its Voice name, else "Voice" and its
 * number, or nothing for 0, a Bubble with no voice yet.
 */
export function voiceShown(place: PlaceOf<"in_session">, voice: number): string {
  return voice === 0 ? "" : (place.names.get(voice) ?? `Voice ${voice}`);
}

/** The round mark `place` shows beside a Bubble of the Voice numbered `voice`. */
export type VoiceMark =
  | { readonly kind: "letter"; readonly letter: string }
  | { readonly kind: "unnamed" }
  | { readonly kind: "person" };

/** @public
 * The round mark beside a Bubble of the Voice numbered `voice`: its Voice name's first letter, as a capital; marked
 * unnamed while the Voice has no Voice name, waiting to be named; or a plain person for 0, a Bubble with no voice yet.
 */
export function voiceMark(place: PlaceOf<"in_session">, voice: number): VoiceMark {
  if (voice === 0) {
    return { kind: "person" };
  }
  const name = place.names.get(voice);
  const first = name === undefined ? undefined : [...new Intl.Segmenter().segment(name)][0];
  return first === undefined ? { kind: "unnamed" } : { kind: "letter", letter: first.segment.toLocaleUpperCase() };
}

/** @public What tapping the circle of the Voice numbered `voice` does, as a screen reader says it: name it, or rename
 * it. */
export function circleLabel(place: PlaceOf<"in_session">, voice: number): string {
  const name = place.names.get(voice);
  return name === undefined ? `Name ${voiceShown(place, voice)}` : `Rename ${name}`;
}

/** @public
 * What You're invited shows on `place`, a page let into a running session that hasn't joined yet: its title, a calm
 * line, My language, by name or null, and Join. Null on any other place, an early Guest's too.
 */
export function invitedShown(place: PlaceOf<"in_session">): {
  readonly title: string;
  readonly line: string;
  readonly speaks: string | null;
  readonly join: string;
} | null {
  if (place.joined || place.recorder.kind === "waiting") {
    return null;
  }
  return {
    title: "You're invited",
    line: "The session is on. Choose My language, then join.",
    speaks: place.speaks === null ? null : nameOf(place.speaks),
    join: WORDS.join,
  };
}

/** @public The calm line the Host's page and a Guest's show in a session no one has spoken in yet; null once there are
 * Bubbles. */
export function listeningLine(place: PlaceOf<"in_session">): string | null {
  return place.bubbles.length === 0 ? "Listening. Captions show here as people speak." : null;
}

/** @public
 * What the foot of the session on `place` shows over its feed: a note that the page is reconnecting; or the button that
 * turns the mic on, which the phone wouldn't do without a tap. Null for nothing.
 */
export function footShown(
  place: PlaceOf<"in_session">,
): { readonly kind: "note"; readonly text: string } | { readonly kind: "mic"; readonly button: string } | null {
  if (place.reconnecting !== null) {
    return { kind: "note", text: WORDS.reconnecting };
  }
  return place.recorder.kind === "refused" ? { kind: "mic", button: WORDS.turnOnMic } : null;
}

// Asking the Front desk, with `headers`, after `after` seconds, to end the session while it starts.
function endingStart(headers: Readonly<Record<string, string>>, after: number): Effect {
  return { kind: "end_start", ...asked(headers, after) };
}

function askingReceipt(headers: Readonly<Record<string, string>>, after: number): Effect {
  return { kind: "ask_receipt", ...asked(headers, after) };
}

// How long the page waits, in seconds, before asking the Front desk again what it is waiting on. Guessed.
const ASKED_AGAIN_AFTER = 2;
// How long after a session ends its last minute is sure to have been charged, in seconds. Guessed.
const CHARGED_WITHIN = 75;
// How long the Front desk has to answer, in seconds, before the page takes it as unreached; and to answer an ask it
// finishes first, renting a GPU or paying back a card, whose person would tap again what is being done. Guessed.
const ANSWERED_WITHIN = 15;
const ANSWERED_SLOWLY_WITHIN = 120;

// How long the Front desk is silent, in seconds, before the page says it can't be reached. Guessed.
const SILENT_AFTER = 3;

// Waiting out the Front desk's silence, on what was `asked` of it to be asked in `after` seconds.
function awaitingSilence(asked: AwaitSilence["asked"], after = 0): AwaitSilence {
  return { kind: "unanswered_in", asked, seconds: after + SILENT_AFTER };
}

// The one way the page asks the Front desk anything: with `headers`, in `after` seconds, given up `within` seconds on.
function asked(headers: Readonly<Record<string, string>>, after = 0, within = ANSWERED_WITHIN): Ask {
  return { after, within, headers };
}

// The Host mark of the start `place` waits on, when it is the Host's page's, so End session may stop it; else null.
function startHostedBy(place: Place): string | null {
  switch (place.kind) {
    case "starting_up":
      return place.hosting ? place.mark : null;
    case "joining":
      return hostsPage(place) ? place.mark : null;
    case "start":
    case "starting":
    case "in_session":
    case "session_ended":
    case "session_lost":
      return null;
  }
}

// Whether `place` is the Host's page: one the Front desk sent in with the Host's way in, which carries no invite.
function hostsPage(place: PlaceOf<"joining" | "in_session">): boolean {
  return place.kind === "in_session" ? place.hosting !== null : place.mark !== null && place.invite === null;
}

// Why the page shows its ask to start a session failed, when it got no answer it could read.
const unreached = "Voicewell couldn't be reached. Please try again.";

// What the page says while it asks the Front desk again by itself, getting no answer.
const stillUnreached = "Voicewell can't be reached. Trying again.";

// Why, when another Group's session is starting or live, as only one may run at once.
const allRoomsBusy = "Every computer is busy. Try again in a few minutes.";

// Asking the Front desk to start a session for the Group `group`, signed in with `signInMark`, speaking `speaks`,
// tapped when the page's own clock read `at`; the start-up is expected to take EXPECTED_AT_FIRST_SECONDS until told.
function startingFor(group: string, signInMark: string, speaks: string, at: number): Step {
  return {
    place: { kind: "starting", speaks, pace: { since: at, expectedSeconds: EXPECTED_AT_FIRST_SECONDS } },
    effects: [
      {
        kind: "start_session",
        ...asked({ [signInHeader]: signInMark, [groupHeader]: group }, 0, ANSWERED_SLOWLY_WITHIN),
      },
    ],
  };
}

// Start shows the session couldn't start, for `why`, still speaking `speaks`.
function failed(why: string, speaks: string | null): Step {
  return { place: { kind: "start", speaks, problem: { kind: "failed", why } }, effects: [] };
}

// The person chose `language` as My language while the page shows `place`. In a session it has joined, the session is
// told; the Bubbles it shows stay as they were, and only speech from then on comes in `language`.
function afterChoosing(place: Place, language: string): Step {
  switch (place.kind) {
    case "start":
      return { place: { ...place, speaks: language }, effects: [] };
    case "in_session":
      return {
        place: { ...place, speaks: language },
        effects: place.joined ? speakingOn(place, language) : [],
      };
    case "starting":
    case "starting_up":
    case "joining":
    case "session_ended":
    case "session_lost":
      throw new Error(`The page got a choice of language while showing ${place.kind}`);
  }
}

// Telling the session of `place` its reader speaks `language`; with no connection, it is told once the page is back.
function speakingOn(place: PlaceOf<"in_session">, language: string): readonly Effect[] {
  return connected(place) ? [speaking(language)] : [];
}

// Telling the session the page's reader speaks `language`.
function speaking(language: string): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language } };
}

/**
 * The line the menu's rows on `place` shows about the session: "Transcribing" in the one Source language to its
 * reader, else "Translating" between each language involved, the Source languages and the reader's; then how many are here.
 */
export function aboutSession(place: PlaceOf<"in_session">): string {
  const involved = [...new Set([...place.sourceLanguages, ...(place.speaks === null ? [] : [place.speaks])])];
  const transcribing =
    place.sourceLanguages.length === 0 || (place.sourceLanguages.length === 1 && involved.length === 1);
  const tag = transcribing
    ? ["Transcribing", ...place.sourceLanguages.map(nameOf)].join(" · ")
    : `Translating · ${involved.map(nameOf).join(" ⇄ ")}`;
  return `${tag} · ${place.here} here`;
}

/** @public
 * What `place`'s feed shows, in order: each Bubble, and each note after the Bubbles before it. A Bubble `opensRun`,
 * showing its Voice's circle and name, unless the item before it is a Bubble of the same Voice.
 */
export function feedShown(place: PlaceOf<"in_session">): readonly FeedEntry[] {
  const feed: FeedEntry[] = [];
  let notes = 0;
  for (const bubble of place.bubbles) {
    for (; notes < place.notes.length && (place.notes[notes] as Note).after < bubble.id; notes += 1) {
      feed.push({ kind: "note", text: (place.notes[notes] as Note).text });
    }
    const before = feed.at(-1);
    feed.push({ kind: "bubble", bubble, opensRun: before?.kind !== "bubble" || before.bubble.voice !== bubble.voice });
  }
  for (const note of place.notes.slice(notes)) {
    feed.push({ kind: "note", text: note.text });
  }
  return feed;
}

/** One item of a session's feed: a Bubble, which may open a Voice's run, or a note. */
export type FeedEntry =
  | { readonly kind: "bubble"; readonly bubble: Bubble; readonly opensRun: boolean }
  | { readonly kind: "note"; readonly text: string };

/** @public The mark `bubble` shows when no Phone speaks its language, so it shows as heard, untranslated; else null. */
export function notTranslatedMark(bubble: Bubble): string | null {
  return bubble.not_translated ? "Another language · not translated" : null;
}

/** The name a reader sees of the language `code`, in its own script; "another language" for one this page, older than
 * the session, doesn't know. */
export function nameOf(code: string): string {
  return targetLanguages[code as keyof typeof targetLanguages] ?? "another language";
}

// The session's languages, as `message` tells them, on `place`; a change of its Source languages, once it has joined,
// is noted in its feed, unless the session had none before, as the Host's first choice.
function afterLanguagesTold(place: PlaceOf<"in_session">, message: SessionLanguages): Step {
  const sourceLanguages = message.spoken;
  const speaks = place.speaks ?? (place.joined ? null : (sourceLanguages[0] ?? null));
  const before = place.sourceLanguages;
  const changed =
    sourceLanguages.length !== before.length || sourceLanguages.some((language) => !before.includes(language));
  // The page's own return changes nothing for its reader, so none of what it is told until it is back is noted.
  const noted = place.joined && place.reconnecting === null && changed && before.length > 0;
  const after = Math.max(-1, ...place.bubbles.map((bubble) => bubble.id));
  const notes = noted ? [...place.notes, { after, text: noteOf(before, message) }] : place.notes;
  const told = { ...place, speaks, sourceLanguages, here: message.here, notes };
  // The session says this Phone joined, speaking its language, once it has sent all its Bubbles again.
  const caughtUp = message.yours && message.change === "joined" && message.language !== null;
  return {
    place:
      place.reconnecting?.kind === "catching_up" && caughtUp
        ? { ...told, bubbles: withResent(place.bubbles, place.reconnecting.resent), reconnecting: null }
        : told,
    effects: [],
  };
}

// The Bubbles a page that showed `before` shows once the session has sent `resent` again: those, which may have become
// fewer meanwhile, after any from before the first of them, read in a language since changed, which aren't sent again.
function withResent(before: readonly Bubble[], resent: readonly (Bubble | BubbleEnded)[]): readonly Bubble[] {
  const now = bubblesShown(resent);
  const first = Math.min(...now.map((bubble) => bubble.id));
  return [...before.filter((bubble) => bubble.id < first), ...now];
}

type Asking = Extract<Reconnecting, { readonly kind: "asking" }>;

// The Front desk told the page on `place`, `asking` for its way back in, `answer`, or nothing it could read.
function afterWayInAnswered(place: PlaceOf<"in_session">, asking: Asking, answer: StartProgress | undefined): Step {
  switch (answer?.kind) {
    case "way_in":
      return connectingAgain(place, asking, answer.session_address, { host_pass: answer.host_pass });
    case "guest_way_in":
      return connectingAgain(place, asking, answer.session_address, { invite: answer.invite });
    case undefined:
    case "getting_a_gpu":
    case "setting_up":
      return { place, effects: [askingProgress(asking.mark, ASKED_AGAIN_AFTER)] };
    case "start_failed":
    case "session_gone":
      return sessionEnded(place, []);
  }
}

function connectingAgain(
  place: PlaceOf<"in_session">,
  { namesToTell }: Asking,
  sessionAddress: string,
  arrival: Arrival,
): Step {
  return {
    place: { ...place, reconnecting: { kind: "connecting", sessionAddress, namesToTell } },
    effects: [connectingTo(sessionAddress, arrival)],
  };
}

// The session let the page, `connecting`, back in on `place`, its audio connection now at `audioPath`: told the language
// its reader speaks, it sends its Bubbles again, or none to a page that hadn't joined yet; a mic that was on comes on.
function letBackIn(
  place: PlaceOf<"in_session">,
  { sessionAddress, namesToTell }: Extract<Reconnecting, { readonly kind: "connecting" }>,
  audioPath: string,
): Step {
  const audioAddress = connectionAddress(sessionAddress, audioPath);
  const speaks = place.joined ? place.speaks : null;
  return {
    place: {
      ...place,
      audioAddress,
      correcting: null,
      reconnecting: speaks === null ? null : { kind: "catching_up", resent: [] },
    },
    effects: [
      ...(speaks === null ? [] : [speaking(speaks)]),
      ...namesToTell.map((message) => ({ kind: "tell_session", connection: "text", message }) as const),
      ...(place.recorder.kind === "resuming" ? [openingMic(audioAddress)] : []),
    ],
  };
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

// What the person is told when a Phone connection closes as `closed` and the page can't go on in the session; the Host
// came with no Invite link. Every close is named, so a new one fails the type check until it has its words.
function lostBecause(closed: ClosedAs, hosting: boolean): string {
  switch (closed) {
    case "NOT_LET_IN":
      return hosting
        ? "The session didn't let this phone back in."
        : "The session didn't let this phone in. Check you have the latest Invite link.";
    case "DROPPED":
      return "The connection to the session was lost.";
  }
}

/** @public
 * What a page that lost its session shows, at the place it was on: the session's feed as it was, or none when it was
 * never let in or no one had spoken yet; then why, and Try again.
 */
export function lostShown(place: PlaceOf<"session_lost">): {
  readonly feed: PlaceOf<"in_session"> | null;
  readonly line: string;
  readonly back: string;
} {
  return {
    feed: place.feed !== null && place.feed.bubbles.length > 0 ? place.feed : null,
    line: lostBecause(place.closed, place.hosting),
    back: WORDS.tryAgain,
  };
}

// A Phone connection closed as `closed`: either one ends the session for the page, which says why and lets go of every
// connection and the mic; a Recording started meanwhile is let go of as it starts.
function afterClosed(place: Place, connection: Connection, closed: ClosedAs): Step {
  const speaks = "speaks" in place ? place.speaks : null;
  switch (place.kind) {
    case "joining":
    case "in_session": {
      if (connection === "audio" && !(place.kind === "in_session" && place.recorder.kind === "recording")) {
        throw new Error(`The page's audio connection closed while showing ${place.kind} without recording`);
      }
      const lettingGo = lettingGoOf(place);
      // A dropped page keeping a mark gets back in through the Front desk, after a pause, so a session it can't reach
      // isn't asked for without one. In its session it stays there meanwhile, its mic to come back on if it was on.
      if (closed === "DROPPED" && place.mark !== null) {
        if (place.kind === "in_session") {
          const { recorder, reconnecting, mark } = place;
          const namesToTell = reconnecting?.kind === "connecting" ? reconnecting.namesToTell : [];
          return {
            place: {
              ...place,
              recorder: micWanted(recorder) ? { kind: "resuming" } : recorder,
              reconnecting: { kind: "asking", mark, namesToTell },
            },
            effects: [...lettingGo, askingProgress(place.mark, ASKED_AGAIN_AFTER)],
          };
        }
        const back = startingUp(speaks, place.mark, ASKED_AGAIN_AFTER, hostsPage(place), place.inviting);
        return { place: back.place, effects: [...lettingGo, ...back.effects] };
      }
      const lost: Place = {
        kind: "session_lost",
        speaks,
        closed,
        feed: place.kind === "in_session" ? { ...place, naming: null, reconnecting: null } : null,
        mark: place.mark,
        hosting: hostsPage(place),
        inviting: place.inviting,
      };
      return { place: lost, effects: lettingGo };
    }
    case "start":
    case "starting":
    case "starting_up":
    case "session_ended":
    case "session_lost":
      throw new Error(`The page's ${connection} connection closed while showing ${place.kind}`);
  }
}

// Letting go of every connection the page has, or is opening, to its session on `place`, and of the mic.
function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

// Whether the person has the mic on, or coming on, though the phone may want a tap first.
function micWanted({ kind }: RecorderPart): boolean {
  return kind === "record_starting" || kind === "resuming" || kind === "refused" || kind === "recording";
}

// The session on `place` has ended, so the page does `lettingGo` and shows Ended; the Host's asks for its Receipt.
function sessionEnded(place: PlaceOf<"in_session">, lettingGo: readonly Effect[]): Step {
  if (place.hosting !== null && place.mark === null) {
    throw new Error("The Host's page was in its session with no Host mark");
  }
  return {
    place: {
      kind: "session_ended",
      speaks: place.speaks,
      hosted: place.hosting === null ? null : { receipt: null, unfolded: false },
      membership: place.membership,
      notStarted: null,
    },
    effects:
      place.hosting === null || place.mark === null
        ? lettingGo
        : [...lettingGo, askingReceipt({ [markHeader]: place.mark }, 0)],
  };
}

// The page is told its state once, while joining or reconnecting, then each Saved and Live line, each change of their voice, each
// correction, each Voice name, and each Bubble as it changes and ends.
function afterTold(place: Place, message: ToPhone): Step {
  switch (message.kind) {
    // The Host's page tells the session what it speaks at once and is in; a Guest's shows You're invited, or after waiting
    // the waiting card's Join. A reopened Host's page invites with the session's own invite, which works as well.
    case "hosts_phone":
    case "guests_phone": {
      if (place.kind === "in_session" && place.reconnecting?.kind === "connecting") {
        return letBackIn(place, place.reconnecting, message.audio_path);
      }
      assertShowing(place, "joining");
      const joined = message.kind === "hosts_phone" && place.speaks !== null;
      const waitsToJoin = message.kind === "guests_phone" && place.waited && place.speaks !== null;
      return {
        place: {
          kind: "in_session",
          audioAddress: connectionAddress(place.sessionAddress, message.audio_path),
          groupName: message.group_name,
          hosting:
            message.kind === "hosts_phone" ? { sessionAddress: place.sessionAddress, invite: message.invite } : null,
          bubbles: [],
          names: new Map(),
          correcting: null,
          justCorrected: new Map(),
          corrections: 0,
          recorder: { kind: joined || waitsToJoin ? "waiting" : "ready" },
          speaks: place.speaks,
          joined,
          sourceLanguages: [],
          here: 0,
          notes: [],
          naming: null,
          mark: place.mark,
          inviting:
            place.inviting ??
            (message.kind === "hosts_phone"
              ? { sessionAddress: place.sessionAddress, invite: message.invite, copied: false }
              : null),
          membership:
            message.kind === "guests_phone" && place.invite !== null
              ? { kind: "offered", of: { sessionAddress: place.sessionAddress, invite: place.invite } }
              : null,
          reconnecting: null,
        },
        effects: joined && place.speaks !== null ? [speaking(place.speaks)] : [],
      };
    }
    case "session_languages":
      assertShowing(place, "in_session");
      return afterLanguagesTold(place, message);
    // The page shows Bubbles alone, which the session sends again as their lines change.
    case "line_saved":
    case "live_line":
    case "live_line_ended":
      assertShowing(place, "in_session");
      return unchanged(place);
    // A correction begins by moving lines to another voice, so the page keeps the Bubbles shown before it, to see what
    // it changes; each move comes before any Bubble it sends, so keeping them again at each changes nothing.
    case "voice_changed":
      assertShowing(place, "in_session");
      return { place: { ...place, correcting: place.bubbles }, effects: [] };
    // Each Bubble it changed was sent again since it began; what it changed of each shows for about 2 seconds.
    case "corrected": {
      assertShowing(place, "in_session");
      const correction = place.corrections + 1;
      const justCorrected = new Map(place.justCorrected);
      for (const before of place.correcting ?? []) {
        const after = place.bubbles.find((bubble) => bubble.id === before.id);
        const change = after === undefined ? null : changeMade(before, after);
        if (change !== null) {
          justCorrected.set(before.id, { correction, change });
        }
      }
      return {
        place: { ...place, correcting: null, justCorrected, corrections: correction },
        effects: [{ kind: "just_corrected_for", seconds: 2, correction }],
      };
    }
    // A voice's Bubbles show its Voice name, as the Stand-in Phone shows them (spec #615, story 23).
    case "voice_named":
      assertShowing(place, "in_session");
      return { place: { ...place, names: new Map(place.names).set(message.voice, message.name) }, effects: [] };
    // Told the Host's Phone alone, as it is let in, and again as it is let back in, when its feed says so already.
    case "voices_not_read": {
      assertShowing(place, "in_session");
      if (place.reconnecting !== null) {
        return unchanged(place);
      }
      const after = Math.max(-1, ...place.bubbles.map((bubble) => bubble.id));
      const text =
        "Voices couldn't be loaded, so this session won't recognise or remember anyone. Captions carry on, and nothing " +
        "needs doing.";
      return { place: { ...place, notes: [...place.notes, { after, text }] }, effects: [] };
    }
    // Told the Host's Phone alone, by the Front desk through the session.
    case "credits_running_low": {
      assertShowing(place, "in_session");
      const after = Math.max(-1, ...place.bubbles.map((bubble) => bubble.id));
      const text =
        "5 minutes of Credits left. Buy Credits in the menu to carry on, or the session ends when they run out.";
      return { place: { ...place, notes: [...place.notes, { after, text }] }, effects: [] };
    }
    // In the Phone's Target language, as heard or translated.
    case "bubble":
    case "bubble_ended":
      assertShowing(place, "in_session");
      if (place.reconnecting?.kind === "catching_up") {
        const resent = [...place.reconnecting.resent, message];
        return { place: { ...place, reconnecting: { kind: "catching_up", resent } }, effects: [] };
      }
      return { place: { ...place, bubbles: bubblesShown([...place.bubbles, message]) }, effects: [] };
    // Nothing more comes of the session, so the page lets go of it, and of the mic.
    case "session_ended":
      assertShowing(place, "in_session");
      return sessionEnded(place, lettingGoOf(place));
  }
}

function afterRecorderTold(place: Place, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page.
    case "timing_check":
      return {
        place,
        effects: [{ kind: "tell_session", connection: "audio", message: answerTimingCheck(message, at) }],
      };
  }
}

// The Front desk began the start, or the session already starting or live, for the Phone keeping `mark`, `inviting`
// with its Invite link from now on; its waiting card goes on filling at `pace`.
function afterStarting(mark: string, speaks: string, hosting: boolean, inviting: Inviting, pace: StartUpPace): Step {
  const asking = startingUp(speaks, mark, 0, hosting, inviting, pace);
  return { place: asking.place, effects: [{ kind: "keep_mark", mark }, ...asking.effects] };
}

// The Front desk told the page how its start is going, `answer`, when the page's own clock read `at`.
function afterProgress(place: PlaceOf<"starting_up">, answer: StartProgress, at: number): Step {
  switch (answer.kind) {
    case "getting_a_gpu":
    case "setting_up":
      return askedAgain({
        ...place,
        stage: { kind: answer.kind },
        pace: {
          // The bar never goes back, so it keeps the tap as its start when that came before the GPU was rented.
          since: Math.min(place.pace?.since ?? at, at - answer.elapsed_seconds),
          expectedSeconds: answer.expected_seconds,
        },
      });
    case "way_in":
      return join(answer.session_address, { host_pass: answer.host_pass }, place);
    case "guest_way_in":
      return join(answer.session_address, { invite: answer.invite }, place);
    // A Guest's page shows Ended, saying the session couldn't start; the Host's, Start with why.
    case "start_failed":
      return guestsStart(place) ? guestsEnded(place, "failed") : failed(answer.why, place.speaks);
    // Its session has ended since: a Guest's page shows Ended, saying so if it waited for the session to start; any
    // other offers to start one.
    case "session_gone":
      return guestsStart(place)
        ? guestsEnded(place, place.stage === null ? null : "ended")
        : { place: { kind: "start", speaks: place.speaks, problem: null }, effects: [] };
  }
}

// Ended on a Guest's page waiting on a start, saying why the session never started, `notStarted`.
function guestsEnded(place: PlaceOf<"starting_up">, notStarted: "ended" | "failed" | null): Step {
  return {
    place: { kind: "session_ended", speaks: place.speaks, hosted: null, membership: null, notStarted },
    effects: [],
  };
}

// Whether `place` waits on the start as a Guest's page: one the Front desk said doesn't host, or opened from an Invite
// link, so knowing the Invite link without hosting. A page reopened with its mark knows neither.
function guestsStart(place: PlaceOf<"starting_up">): boolean {
  return !place.hosting && place.inviting !== null;
}

// The page asks again how its start is going, still showing `place`.
function askedAgain(place: PlaceOf<"starting_up">): Step {
  return { place, effects: [askingProgress(place.mark, ASKED_AGAIN_AFTER)] };
}

// How long a start-up is taken to last, in seconds, until the Front desk says how long recent ones took.
const EXPECTED_AT_FIRST_SECONDS = 180;
// How full the waiting card is when it stops filling at pace and starts slowing; and how full it shows on a page sent
// in from the Front desk with no start-up to follow.
const ON_PACE_UNTIL = 0.8;
const FILLED_AT_MOST = 0.95;

/**
 * How full the waiting card is, from 0 to 1, `elapsed` seconds into a start-up expected to take `expected`: on pace
 * until ON_PACE_UNTIL, then slowing as it runs long, so it keeps moving and never fills.
 */
function filledAfter(elapsed: number, expected: number): number {
  const onPace = Math.max(0, elapsed) / expected;
  if (onPace <= ON_PACE_UNTIL) {
    return onPace;
  }
  const left = 1 - ON_PACE_UNTIL;
  return 1 - left / (1 + (onPace - ON_PACE_UNTIL) / left);
}

// How full the waiting card is at `pace` when the page's own clock reads `at`; empty with no pace yet.
function filledAt(pace: StartUpPace | null, at: number): number {
  return pace === null ? 0 : filledAfter(at - pace.since, pace.expectedSeconds);
}

// The words under the waiting card's title, in order: while the session's GPU is found, while it is set up, and
// once the page connects to the session.
const FINDING = "Finding a computer";
const SETTING_UP = "Setting up";
const STARTING = "Starting";

/**
 * The waiting card: while the session starts, `filling` from 0 to 1, titled Invite people with its `status` beneath;
 * once ready, the one `button` to tap, which starts the mic.
 */
export type WaitingShown =
  | {
      readonly kind: "filling";
      readonly title: typeof WORDS.invitePeople;
      readonly status: string;
      readonly filled: number;
    }
  | { readonly kind: "ready"; readonly button: typeof WORDS.startSession | typeof WORDS.join };

/** @public
 * The waiting card `place` shows when the page's own clock reads `at`, the Host's page and an early Guest's alike.
 * Null on a place that isn't waiting, or a Guest's before it is told the session isn't ready.
 */
export function waitingShown(place: Place, at: number): WaitingShown | null {
  const filling = (status: string, filled: number) =>
    ({ kind: "filling", title: WORDS.invitePeople, status, filled }) as const;
  switch (place.kind) {
    case "starting":
      return filling(FINDING, filledAt(place.pace, at));
    case "starting_up":
      if (!place.hosting && place.stage === null) {
        return null;
      }
      return filling(place.stage?.kind === "setting_up" ? SETTING_UP : FINDING, filledAt(place.pace, at));
    case "joining":
      if (!hostsPage(place) && !place.waited) {
        return null;
      }
      return filling(STARTING, place.pace === null ? FILLED_AT_MOST : filledAt(place.pace, at));
    case "in_session":
      return place.recorder.kind === "waiting"
        ? { kind: "ready", button: place.hosting === null ? WORDS.join : WORDS.startSession }
        : null;
    case "start":
    case "session_ended":
    case "session_lost":
      return null;
  }
}

// The page connects to the session at `sessionAddress` with `arrival`, the Front desk's way in, from `from`, the start
// it waited on, its card going on filling at its pace; it has waited when the Front desk said the session wasn't ready.
function join(sessionAddress: string, arrival: Arrival, from: PlaceOf<"starting_up">): Step {
  return {
    place: {
      kind: "joining",
      sessionAddress,
      speaks: from.speaks,
      mark: from.mark,
      invite: "invite" in arrival ? arrival.invite : null,
      inviting: from.inviting,
      waited: from.stage !== null,
      pace: from.pace,
    },
    effects: [connectingTo(sessionAddress, arrival)],
  };
}

// Opening the page's text connection to the session at `sessionAddress`, with `arrival`.
function connectingTo(sessionAddress: string, arrival: Arrival): Effect {
  const address = connectionAddress(sessionAddress, arrivalPath(arrival));
  return { kind: "connect", connection: "text", within: ANSWERED_WITHIN, address };
}

// The page goes on showing `place` and does nothing, as for a message it can't read, so one bad message never breaks
// the place.
function unchanged(place: Place): Step {
  return { place, effects: [] };
}

// What the page does on a happening holds only while its recorder's part is one of `kinds`; on any other place the happening is
// a bug.
function assertRecorder<Kind extends RecorderPart["kind"]>(
  place: Place,
  ...kinds: readonly Kind[]
): asserts place is PlaceOf<"in_session"> & {
  readonly recorder: Extract<RecorderPart, { readonly kind: Kind }>;
} {
  assertShowing(place, "in_session");
  if (!(kinds as readonly string[]).includes(place.recorder.kind)) {
    throw new Error(`The page got a happening for ${kinds.join(" or ")} while its recorder was ${place.recorder.kind}`);
  }
}

// What the page does on a happening holds only while it shows `kind`; on any other place the happening is a bug.
function assertShowing<Kind extends Place["kind"]>(place: Place, kind: Kind): asserts place is PlaceOf<Kind> {
  if (place.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while showing ${place.kind}`);
  }
}

// A Guest's Phone page sent in by the Front desk, so the first message it receives that lets a Phone in takes it into
// the session. Never reached: a page made from what it was sent only shows.
const NEVER_REACHED: Place = {
  kind: "joining",
  sessionAddress: "http://session",
  speaks: null,
  mark: null,
  invite: "nowhere",
  inviting: null,
  waited: false,
  pace: null,
};

// The message that lets a Guest's Phone in, for a page let in before what it was sent. The Viewer draws no menu, which
// alone shows the Group's name, so the name is left empty.
const LET_IN: ToPhone = { kind: "guests_phone", audio_path: "/audio", group_name: "" };

/** @public
 * Every place a Phone page showed at each second, exactly as it was, from `received`, each message it was sent and its
 * second, in order; a page `alreadyLetIn` shows let in as a Guest's from the start, any other joining until let in.
 */
export function placesShown(
  received: readonly { readonly at: number; readonly message: ToPhone }[],
  alreadyLetIn: boolean,
): (at: number) => Place {
  const messages = alreadyLetIn ? [{ at: Number.NEGATIVE_INFINITY, message: LET_IN }, ...received] : received;
  let place = NEVER_REACHED;
  const shown = [{ at: Number.NEGATIVE_INFINITY, place }];
  const correctionsEnding: { at: number; correction: number }[] = [];
  const take = (at: number, step: Step) => {
    place = step.place;
    for (const effect of step.effects) {
      if (effect.kind === "just_corrected_for") {
        correctionsEnding.push({ at: at + effect.seconds, correction: effect.correction });
      }
    }
    shown.push({ at, place });
  };
  const endCorrectionsUntil = (until: number) => {
    correctionsEnding.sort((one, other) => one.at - other.at);
    for (let ending = correctionsEnding[0]; ending !== undefined && ending.at <= until; ending = correctionsEnding[0]) {
      correctionsEnding.shift();
      take(ending.at, next(place, { kind: "just_corrected_over", correction: ending.correction }));
    }
  };
  for (const { at, message } of messages) {
    endCorrectionsUntil(at);
    take(at, next(place, { kind: "message_arrived", text: JSON.stringify(message) }));
  }
  endCorrectionsUntil(Number.POSITIVE_INFINITY);
  // The place shown at `at`: the last that began by then, found by halving.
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
    return (shown[low] as { readonly place: Place }).place;
  };
}

/** @public
 * The page's sign-in, kept apart from what it shows of sessions: the page asks the Front desk whether it is signed in
 * with the sign-in mark it keeps, or null for none; it is signed out, offering Google's sign-in button for the client
 * `googleClientId`, and is signing in with Google's answer, `idToken`; or it is signed in as `name`, with `mark`.
 */
export type SignIn =
  // While checking it holds the `group` the last start from this phone was for, or null. Checking or signing in, it is
  // `silent` once the Front desk hasn't answered for long enough to say it can't be reached.
  | {
      readonly kind: "checking";
      readonly mark: string | null;
      readonly group: GroupShown | null;
      readonly silent: boolean;
    }
  | { readonly kind: "signed_out"; readonly googleClientId: string }
  | { readonly kind: "signing_in"; readonly idToken: string; readonly silent: boolean }
  | {
      readonly kind: "signed_in";
      readonly mark: string;
      readonly name: string;
      // The Account's Credits, in words, with their `history`, each line in words, newest first.
      readonly credits: string;
      readonly history: readonly string[];
      // What Refund would pay back, in words, or null for nothing.
      readonly refundable: string | null;
      // The Receipts of the sessions it hosted, figure by figure, newest first.
      readonly receipts: readonly Receipt[];
      // The offers Buy makes, each in words.
      readonly buys: readonly string[];
      // Why the last Buy didn't open Stripe's Checkout page, or null.
      readonly buyNote: string | null;
      // How the last Refund went, or null.
      readonly refundNote: string | null;
      // How the last ask to delete the Account went, or null.
      readonly deleteNote: string | null;
      // The Account's Groups, null until the Front desk has said which they are.
      readonly groups: readonly GroupShown[] | null;
      // The Group Start starts a session for, or null while the Account has none.
      readonly group: GroupShown | null;
      // Why the last ask about Groups failed, or null.
      readonly groupsNote: string | null;
    };

/** One session's Receipt, figure by figure, as the Front desk hands it over. */
export type Receipt = SignedIn["receipts"][number];

/** Something that happened to the page's sign-in. An answer about one it no longer holds changes nothing, but that an
 * old one has ended. */
export type SignInHappening =
  // The Front desk answered the page's ask of signing in, or whether it is signed in, with `text`, as received.
  | ({ readonly kind: "sign_in_answered" } & Answer)
  // The page's ask of signing in, or whether it is signed in got no answer.
  | ({ readonly kind: "sign_in_unreached" } & Unanswered)
  // The Front desk answered the page's ask to end the old sign-in its headers carry, or didn't.
  | ({ readonly kind: "sign_out_answered" } & Answer)
  | ({ readonly kind: "sign_out_unreached" } & Unanswered)
  // The time has come to say so if the Front desk has yet to answer whether the page is signed in, or to sign it in.
  | StillUnanswered
  // The time has come to ask `ask` again.
  | { readonly kind: "ask_due"; readonly ask: AccountAsk }
  // Google's sign-in button signed the person in, giving `idToken` for the Front desk.
  | { readonly kind: "google_signed_in"; readonly idToken: string }
  // The person tapped Sign out.
  | { readonly kind: "sign_out_tapped" }
  // The person tapped Buy on the offer at the place `offer` among those shown.
  | { readonly kind: "buy_tapped"; readonly offer: number }
  // The Front desk answered Buy with `text`, as received.
  | ({ readonly kind: "buy_answered" } & Answer)
  // Buy got no answer.
  | ({ readonly kind: "buy_unreached" } & Unanswered)
  // The person opened Refund's page, which asks again what would be paid back.
  | { readonly kind: "refund_opened" }
  // The person tapped Refund.
  | { readonly kind: "refund_tapped" }
  // The Front desk answered Refund with `text`, as received.
  | ({ readonly kind: "refund_answered" } & Answer)
  // Refund got no answer.
  | ({ readonly kind: "refund_unreached" } & Unanswered)
  // The person tapped Delete my Account, on the page saying what deleting does.
  | { readonly kind: "delete_account_tapped" }
  // The Front desk answered deleting the Account with `text`, as received.
  | ({ readonly kind: "delete_account_answered" } & Answer)
  // Deleting the Account got no answer.
  | ({ readonly kind: "delete_account_unreached" } & Unanswered)
  // The session the page was in ended.
  | { readonly kind: "session_ended" }
  // The person tapped Start's Group row, which asks again for the Account's Groups.
  | { readonly kind: "group_row_tapped" }
  // The Front desk answered the page's ask for its Account's Groups with `text`, as received.
  | ({ readonly kind: "groups_answered" } & Answer)
  // The person chose `group`, one of the Account's, on Start's Group pop-up.
  | { readonly kind: "group_chosen"; readonly group: GroupShown }
  // The person typed `name`, as typed, on Start's New Group form, to make a Group of that name.
  | { readonly kind: "group_named"; readonly name: string }
  // The Front desk answered the page's ask to make a Group with `text`, as received.
  | ({ readonly kind: "group_made_answered" } & Answer)
  // The page's ask for its Groups, or to make one, got no answer.
  | ({ readonly kind: "groups_unreached" | "group_made_unreached" } & Unanswered);

/** @public Something the page does for its sign-in. */
export type SignInEffect =
  // Make the Phone page ask `ask` of the Front desk; its answer comes back as sign_in_answered, or sign_in_unreached.
  | ({ readonly kind: "ask_front_desk"; readonly ask: "account" | "sign_in" } & Ask)
  // Keep `mark`, the sign-in mark, in the browser's own storage, in place of any kept before; null keeps none.
  | { readonly kind: "keep_sign_in"; readonly mark: string | null }
  // Ask the Front desk to end the sign-in its headers carry; its answer comes back as sign_out_answered, or
  // sign_out_unreached.
  | ({ readonly kind: "ask_sign_out" } & Ask)
  // Keep `mark`, a sign-in the page signed out of, among those the Front desk is yet to end, until forgotten.
  | { readonly kind: "keep_old_sign_in"; readonly mark: string }
  | { readonly kind: "forget_old_sign_in"; readonly mark: string }
  | AwaitSilence
  // After `seconds`, come back as ask_due for `ask`.
  | { readonly kind: "ask_due_in"; readonly seconds: number; readonly ask: AccountAsk }
  // Open a tab for Stripe's Checkout page, as the person taps, and make the Phone page ask buy of the Front desk; its
  // answer comes back as buy_answered, or buy_unreached.
  | ({ readonly kind: "ask_buy" } & Ask)
  // Close the tab opened for Stripe's Checkout page, as no page came to show in it.
  | { readonly kind: "close_checkout" }
  // Make the Phone page ask refund of the Front desk; its answer comes back as refund_answered, or refund_unreached.
  | ({ readonly kind: "ask_refund" } & Ask)
  // Make the Phone page ask delete_account of the Front desk; its answer comes back as delete_account_answered, or
  // delete_account_unreached.
  | ({ readonly kind: "ask_delete_account" } & Ask)
  // Show Stripe's Checkout page at `address` in the tab opened for it, so the page, and any session in it, stays.
  | { readonly kind: "open_checkout"; readonly address: string }
  // Ask the Front desk `ask`, where the Phone link's groups or makeGroup says; its answer comes back as
  // groups_answered or group_made_answered, or as unreached.
  | ({ readonly kind: "ask_groups"; readonly ask: "groups" | "make_group" } & Ask);

/** What the page asks of its Account again a while later: the Account itself, or its Groups. */
type AccountAsk = "account" | "groups";

/** The page's sign-in next, and what it does for it, in this order. */
export interface SignInStep {
  readonly signIn: SignIn;
  readonly effects: readonly SignInEffect[];
}

/** @public
 * The page's sign-in when it opens keeping the sign-in mark `keptMark`, or null for none, and what the last start here
 * kept, `keptStart`. It ends each of `oldMarks`, signed out of here but not known to have ended.
 */
export function signInOpened(
  keptMark: string | null,
  keptStart: string | null = null,
  oldMarks: readonly string[] = [],
): SignInStep {
  const { signIn, effects } = checking(keptMark, readKept(keptStart).group);
  return { signIn, effects: [...effects, ...oldMarks.map((mark) => endingSignIn({ [signInHeader]: mark }, 0))] };
}

// Asking the Front desk, with `headers`, after `after` seconds, to end the old sign-in they carry.
function endingSignIn(headers: Readonly<Record<string, string>>, after: number): SignInEffect {
  return { kind: "ask_sign_out", ...asked(headers, after) };
}

// The page asks whether it is signed in with `mark`, holding the Group last started for, `group`.
function checking(mark: string | null, group: GroupShown | null): SignInStep {
  return {
    signIn: { kind: "checking", mark, group, silent: false },
    effects: [askingAccount(mark), awaitingSilence("sign_in")],
  };
}

// Asking the Front desk in `after` seconds for the Account signed in to with `mark`, null for none.
function askingAccount(mark: string | null, after = 0): SignInEffect {
  const headers = mark === null ? {} : { [signInHeader]: mark };
  return { kind: "ask_front_desk", ask: "account", ...asked(headers, after) };
}

// Asking the Front desk in `after` seconds to sign the page in with Google's `idToken`.
function askingToSignIn(idToken: string, after = 0): SignInEffect {
  return { kind: "ask_front_desk", ask: "sign_in", ...asked({ [googleIdTokenHeader]: idToken }, after) };
}

// The page gives up its sign-in, doing `giving` for it, and asks anew as one with none.
function signedOutOf(giving: readonly SignInEffect[]): SignInStep {
  const { signIn, effects } = checking(null, null);
  return { signIn, effects: [{ kind: "keep_sign_in", mark: null }, ...giving, ...effects] };
}

// The sign-in mark the page holds as `signIn`, or null for none.
function markHeld(signIn: SignIn): string | null {
  return signIn.kind === "checking" || signIn.kind === "signed_in" ? signIn.mark : null;
}

/** @public
 * The page's sign-in after `happening`, while it is `signIn`. The same inputs always give the same step. A happening
 * that can't come then, such as Google's answer while signed in, is a bug and throws.
 */
export function nextSignIn(signIn: SignIn, happening: SignInHappening): SignInStep {
  // Whoever is signed in since, the old sign-in is ended, asked again until the Front desk says it is.
  if (happening.kind === "sign_out_answered" || happening.kind === "sign_out_unreached") {
    const { headers } = happening;
    const ended = happening.kind === "sign_out_answered" && readSignInState(happening.text)?.kind === "signed_out";
    const mark = headers[signInHeader];
    return {
      signIn,
      effects:
        ended && mark !== undefined
          ? [{ kind: "forget_old_sign_in", mark }]
          : [endingSignIn(headers, ASKED_AGAIN_AFTER)],
    };
  }
  // What the Front desk says of a sign-in the page no longer holds, having asked before it was signed out of.
  if ("headers" in happening && (happening.headers[signInHeader] ?? null) !== markHeld(signIn)) {
    return { signIn, effects: [] };
  }
  switch (happening.kind) {
    case "sign_in_answered": {
      const answer = readSignInState(happening.text);
      if (answer === undefined) {
        // An answer the page can't read, such as an error page from on the way, is taken as no answer.
        return nextSignIn(signIn, { kind: "sign_in_unreached", headers: happening.headers });
      }
      switch (answer.kind) {
        case "signed_in": {
          const before = signIn.kind === "signed_in" ? signIn : null;
          const groups = before?.groups ?? null;
          return {
            signIn: {
              kind: "signed_in",
              mark: answer.mark,
              name: answer.name,
              credits: answer.credits,
              history: answer.history,
              refundable: answer.refundable,
              receipts: answer.receipts,
              buys: answer.buy_offers,
              buyNote: null,
              // Kept as the Credits it left are shown.
              refundNote: signIn.kind === "signed_in" ? signIn.refundNote : null,
              deleteNote: signIn.kind === "signed_in" ? signIn.deleteNote : null,
              groups,
              group: before?.group ?? (signIn.kind === "checking" ? signIn.group : null),
              groupsNote: before?.groupsNote ?? null,
            },
            effects: [
              { kind: "keep_sign_in", mark: answer.mark },
              // Start shows the Account's Groups once known; asked once, and again as the Group row is tapped.
              ...(groups === null ? [askingGroups(answer.mark)] : []),
            ],
          };
        }
        case "signed_out":
          return {
            signIn: { kind: "signed_out", googleClientId: answer.google_client_id },
            effects: [{ kind: "keep_sign_in", mark: null }],
          };
      }
      break;
    }
    case "sign_in_unreached":
      switch (signIn.kind) {
        case "checking":
          return { signIn, effects: [askingAccount(signIn.mark, ASKED_AGAIN_AFTER)] };
        case "signing_in":
          return { signIn, effects: [askingToSignIn(signIn.idToken, ASKED_AGAIN_AFTER)] };
        // Asked again after a session, its Credits and Receipts stay as last shown.
        case "signed_in":
          return { signIn, effects: [] };
        case "signed_out":
          throw new Error(`The page's sign-in got no answer while ${signIn.kind}`);
      }
      break;
    case "still_unanswered":
      return signIn.kind === "checking" || signIn.kind === "signing_in"
        ? { signIn: { ...signIn, silent: true }, effects: [] }
        : { signIn, effects: [] };
    case "google_signed_in":
      if (signIn.kind !== "signed_out") {
        throw new Error(`Google signed the page in while ${signIn.kind}`);
      }
      return {
        signIn: { kind: "signing_in", idToken: happening.idToken, silent: false },
        effects: [askingToSignIn(happening.idToken), awaitingSilence("sign_in")],
      };
    // The Account's Credits and Receipts change once the session's GPU is found gone, up to a minute after.
    case "session_ended": {
      if (signIn.kind !== "signed_in") {
        return { signIn, effects: [] };
      }
      return {
        // A refund held until the session ended is made now.
        signIn: { ...signIn, refundNote: null },
        effects: [askingAccount(signIn.mark), { kind: "ask_due_in", seconds: CHARGED_WITHIN, ask: "account" }],
      };
    }
    // Made only once due, not sent to wait by its own `after`: that would use the old sign-in after signing out.
    case "ask_due":
      if (signIn.kind !== "signed_in") {
        return { signIn, effects: [] };
      }
      return {
        signIn,
        effects: [happening.ask === "account" ? askingAccount(signIn.mark) : askingGroups(signIn.mark)],
      };
    case "sign_out_tapped":
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person signed out while ${signIn.kind}`);
      }
      // Signed out at once, whether or not the Front desk can be reached: the old sign-in is kept only to be ended.
      return signedOutOf([
        { kind: "keep_old_sign_in", mark: signIn.mark },
        endingSignIn({ [signInHeader]: signIn.mark }, 0),
      ]);
    case "buy_tapped":
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person tapped Buy while ${signIn.kind}`);
      }
      return {
        signIn: { ...signIn, buyNote: null },
        effects: [
          { kind: "ask_buy", ...asked({ [signInHeader]: signIn.mark, [buyOfferHeader]: String(happening.offer) }) },
        ],
      };
    case "buy_answered": {
      const answer = readBuyAnswer(happening.text);
      if (answer === undefined) {
        // An answer the page can't read, such as an error page from on the way, is taken as no answer.
        return nextSignIn(signIn, { kind: "buy_unreached", headers: happening.headers });
      }
      return { signIn, effects: [{ kind: "open_checkout", address: answer.address }] };
    }
    case "buy_unreached":
      if (signIn.kind !== "signed_in") {
        throw new Error(`Buy got no answer while ${signIn.kind}`);
      }
      return {
        signIn: { ...signIn, buyNote: "Buying couldn't start. Try again." },
        effects: [{ kind: "close_checkout" }],
      };
    case "refund_opened":
      return signIn.kind !== "signed_in" ? { signIn, effects: [] } : { signIn, effects: [askingAccount(signIn.mark)] };
    case "refund_tapped":
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person tapped Refund while ${signIn.kind}`);
      }
      return {
        signIn: { ...signIn, refundNote: null },
        effects: [{ kind: "ask_refund", ...asked({ [signInHeader]: signIn.mark }, 0, ANSWERED_SLOWLY_WITHIN) }],
      };
    case "refund_answered": {
      const answer = readRefundAnswer(happening.text);
      if (answer === undefined) {
        // An answer the page can't read, such as an error page from on the way, is taken as no answer.
        return nextSignIn(signIn, { kind: "refund_unreached", headers: happening.headers });
      }
      if (signIn.kind !== "signed_in") {
        throw new Error(`Refund was answered while ${signIn.kind}`);
      }
      const refundNote =
        answer.kind === "refund_held" ? "Your refund will be made when your session ends." : answer.text;
      // Asked again, to show the Credits left and the refund in their history.
      return {
        signIn: { ...signIn, refundNote },
        effects: [askingAccount(signIn.mark)],
      };
    }
    case "refund_unreached":
      if (signIn.kind !== "signed_in") {
        throw new Error(`Refund got no answer while ${signIn.kind}`);
      }
      return { signIn: { ...signIn, refundNote: "The refund couldn't be asked for. Try again." }, effects: [] };
    case "delete_account_tapped":
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person deleted their Account while ${signIn.kind}`);
      }
      return {
        signIn: { ...signIn, deleteNote: null },
        effects: [{ kind: "ask_delete_account", ...asked({ [signInHeader]: signIn.mark }, 0, ANSWERED_SLOWLY_WITHIN) }],
      };
    case "delete_account_answered": {
      const answer = readDeleteAccountAnswer(happening.text);
      if (answer === undefined) {
        // An answer the page can't read, such as an error page from on the way, is taken as no answer.
        return nextSignIn(signIn, { kind: "delete_account_unreached", headers: happening.headers });
      }
      if (signIn.kind !== "signed_in") {
        throw new Error(`Deleting the Account was answered while ${signIn.kind}`);
      }
      switch (answer.kind) {
        // The page then finds itself signed out, its sign-in gone with the Account.
        case "account_deleted":
          return signedOutOf([]);
        // Signed out once the session ends, when the page asks again.
        case "deletion_held":
          return {
            signIn: { ...signIn, deleteNote: "Your Account will be deleted when your session ends." },
            effects: [],
          };
      }
      break;
    }
    // Until the Groups are first known, the page is asking for them already.
    case "group_row_tapped":
      return signIn.kind !== "signed_in" || signIn.groups === null
        ? { signIn, effects: [] }
        : { signIn, effects: [askingGroups(signIn.mark)] };
    case "groups_answered": {
      if (signIn.kind !== "signed_in") {
        return { signIn, effects: [] };
      }
      const answer = readGroupsAnswer(happening.text);
      if (answer === undefined || answer.ids.length !== answer.names.length) {
        return nextSignIn(signIn, { kind: "groups_unreached", headers: happening.headers });
      }
      const listed = answer.ids.map((id, at) => ({ id, name: answer.names[at] as string }));
      // No Group ever goes, so one the page has that isn't listed was made since it asked.
      const groups = [...listed, ...(signIn.groups ?? []).filter(({ id }) => !answer.ids.includes(id))];
      // The Group last started for, while the Account still has it, else its first, if any.
      const group = groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null;
      return { signIn: { ...signIn, groups, group, groupsNote: null }, effects: [] };
    }
    case "group_chosen":
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person chose a Group while ${signIn.kind}`);
      }
      return { signIn: { ...signIn, group: happening.group }, effects: [] };
    case "group_named": {
      if (signIn.kind !== "signed_in") {
        throw new Error(`The person named a Group while ${signIn.kind}`);
      }
      const name = happening.name.trim();
      if (name === "") {
        return { signIn, effects: [] };
      }
      return {
        signIn,
        effects: [
          {
            kind: "ask_groups",
            ask: "make_group",
            ...asked({ [signInHeader]: signIn.mark, [groupNameHeader]: encodeURIComponent(name) }),
          },
        ],
      };
    }
    case "group_made_answered": {
      if (signIn.kind !== "signed_in") {
        return { signIn, effects: [] };
      }
      const answer = readMakeGroupAnswer(happening.text);
      if (answer === undefined) {
        return nextSignIn(signIn, { kind: "group_made_unreached", headers: happening.headers });
      }
      const group = { id: answer.group, name: answer.name };
      return {
        signIn: { ...signIn, groups: [...(signIn.groups ?? []), group], group, groupsNote: null },
        effects: [],
      };
    }
    case "group_made_unreached":
      return signIn.kind !== "signed_in"
        ? { signIn, effects: [] }
        : { signIn: { ...signIn, groupsNote: unreached }, effects: [] };
    // Once known, the Groups stay as last listed.
    case "groups_unreached":
      return signIn.kind !== "signed_in" || signIn.groups !== null
        ? { signIn, effects: [] }
        : {
            signIn: { ...signIn, groupsNote: stillUnreached },
            effects: [{ kind: "ask_due_in", seconds: ASKED_AGAIN_AFTER, ask: "groups" }],
          };
    case "delete_account_unreached":
      if (signIn.kind !== "signed_in") {
        throw new Error(`Deleting the Account got no answer while ${signIn.kind}`);
      }
      return {
        signIn: { ...signIn, deleteNote: "Deleting your Account couldn't be asked for. Try again." },
        effects: [],
      };
  }
}

/** @public
 * What the page shows of its sign-in wherever it offers to start a session: Google's sign-in button, or whom it is
 * signed in as and its Account, as `signIn` holds them; or nothing while it waits for the Front desk.
 */
export function signInShown(signIn: SignIn):
  | { readonly kind: "google_button"; readonly googleClientId: string }
  | {
      readonly kind: "signed_in";
      readonly name: string;
      readonly credits: string;
      readonly history: readonly string[];
      readonly receipts: readonly Receipt[];
      readonly buys: readonly string[];
      readonly buyNote: string | null;
      readonly deleteNote: string | null;
    }
  | null {
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return null;
    case "signed_out":
      return { kind: "google_button", googleClientId: signIn.googleClientId };
    case "signed_in":
      return {
        kind: "signed_in",
        name: signIn.name,
        credits: signIn.credits,
        history: signIn.history,
        receipts: signIn.receipts,
        buys: signIn.buys,
        buyNote: signIn.buyNote,
        deleteNote: signIn.deleteNote,
      };
  }
}

/** @public
 * What Refund's own page says on `place`, signed in as `signIn`: a `line` with the amount paid back, whether Refund is
 * `offered` under it, and how the last one went, or null; null while signed out. While hosting, it waits for the end.
 */
export function refundShown(
  place: Place,
  signIn: SignIn,
): { readonly line: string; readonly offered: boolean; readonly note: string | null } | null {
  if (signIn.kind !== "signed_in") {
    return null;
  }
  const { refundable, refundNote } = signIn;
  if (refundable === null) {
    const line = refundNote ?? `You have no unused bought Credits to refund. ${GIFTS_STAY}`;
    return { line, offered: false, note: null };
  }
  const line = hostedHere(place)
    ? `When your session ends, what is left of your bought Credits, ${refundable} now, goes back to the card you paid with. ${GIFTS_STAY}`
    : `${refundable} goes back to the card you paid with. It is all your unused bought Credits. ${GIFTS_STAY}`;
  return { line, offered: true, note: refundNote };
}
const GIFTS_STAY = "Gifts are never refunded.";

// Whether the person hosts the session `place` shows, starting, running or lost.
function hostedHere(place: Place): boolean {
  switch (place.kind) {
    case "starting":
      return true;
    case "starting_up":
    case "session_lost":
      return place.hosting;
    case "joining":
    case "in_session":
      return hostsPage(place);
    case "start":
    case "session_ended":
      return false;
  }
}

// Asking the Front desk for the Account's Groups, signed in with `mark`.
function askingGroups(mark: string): SignInEffect {
  return { kind: "ask_groups", ask: "groups", ...asked({ [signInHeader]: mark }) };
}

/** @public Tapping Start session, or Start another session, on a page signed in as `signIn`, when the page's own clock
 * read `at`: for the Group it holds. */
export function startTapped(signIn: SignIn, at: number): Happening {
  return signIn.kind === "signed_in"
    ? { kind: "start_tapped", signInMark: signIn.mark, group: signIn.group, at }
    : { kind: "start_tapped", signInMark: null, group: null, at };
}

/** @public
 * What the page shows on `place`, signed in as `signIn`, while the Front desk or the session is yet to say what else
 * to: its title, and that Voicewell can't be reached once the Front desk has been silent for long. Null once told.
 */
export function unansweredShown(
  place: Place,
  signIn: SignIn,
): { readonly title: string; readonly line: string | null } | null {
  const shown = (silent: boolean) => ({ title: WORDS.voicewell, line: silent ? stillUnreached : null });
  switch (place.kind) {
    case "start":
      return signIn.kind === "checking" || signIn.kind === "signing_in" ? shown(signIn.silent) : null;
    case "starting_up":
      return waitingShown(place, 0) === null ? shown(place.silent) : null;
    case "joining":
      return waitingShown(place, 0) === null ? shown(false) : null;
    case "starting":
    case "in_session":
    case "session_ended":
    case "session_lost":
      return null;
  }
}

/** @public
 * What Start shows on `place`, signed in as `signIn`, any problem in words; null while the page waits for the Front
 * desk. Signed out: what Voicewell does and Google's button. Signed in: the Group, My language and Start session.
 */
export function startShown(
  place: PlaceOf<"start">,
  signIn: SignIn,
):
  | {
      readonly kind: "signed_out";
      readonly title: string;
      readonly line: string;
      readonly googleClientId: string;
      readonly problem: string | null;
    }
  | {
      readonly kind: "signed_in";
      readonly title: string;
      readonly problem: string | null;
      readonly group: string | null;
      readonly speaks: string | null;
      readonly start: string;
    }
  | null {
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return null;
    case "signed_out":
      return {
        kind: "signed_out",
        title: WORDS.voicewell,
        line: "Live captions for everyone in the room, each in their own language.",
        googleClientId: signIn.googleClientId,
        problem: problemShown(place, signIn),
      };
    case "signed_in":
      return {
        kind: "signed_in",
        title: "New session",
        problem: problemShown(place, signIn),
        group: signIn.group?.name ?? (hasNoGroup(signIn) ? "None" : null),
        speaks: place.speaks === null ? null : nameOf(place.speaks),
        start: WORDS.startSession,
      };
  }
}

// Whether the Account signed in to is known to have no Group.
function hasNoGroup(signIn: Extract<SignIn, { readonly kind: "signed_in" }>): boolean {
  return signIn.group === null && signIn.groups?.length === 0;
}

// What Start says is in the way of a session, in words, or null for nothing: why the last couldn't start; else what is
// missing now, a first Group at all times and the rest once Start session was tapped without it.
function problemShown(place: PlaceOf<"start">, signIn: SignIn): string | null {
  if (place.problem?.kind === "failed") {
    return place.problem.why;
  }
  const tapped = place.problem !== null;
  if (signIn.kind !== "signed_in") {
    return tapped ? "Sign in with Google to start a session." : null;
  }
  if (tapped && signIn.group !== null && place.speaks === null) {
    return "Choose My language first.";
  }
  if (signIn.groupsNote !== null) {
    return signIn.groupsNote;
  }
  if (hasNoGroup(signIn)) {
    return "Make a Group first, from the Group row.";
  }
  return tapped && signIn.group === null ? WORDS.findingGroups : null;
}

/** @public The Groups Start offers, signed in as `signIn`, each marked if chosen; null until known. */
export function groupChoice(signIn: SignIn): readonly (GroupShown & { readonly chosen: boolean })[] | null {
  return signIn.kind !== "signed_in"
    ? null
    : (signIn.groups?.map((group) => ({ ...group, chosen: group.id === signIn.group?.id })) ?? null);
}

/** The sign-in mark a start of a session from the page carries, or null while it isn't signed in. */
export function signInMark(signIn: SignIn): string | null {
  return signIn.kind === "signed_in" ? signIn.mark : null;
}

/** One line of a Receipt as the page shows it: a figure, the total, which shows bold, or a closing note. */
export type ReceiptLine =
  | { readonly kind: "figure" | "total"; readonly label: string; readonly value: string }
  | { readonly kind: "note"; readonly label: string };

/** `receipt` as the page shows it, one short line per figure, in the order a person reads a bill. */
export function receiptLines(receipt: Receipt): readonly ReceiptLine[] {
  const figure = (label: string, value: string): ReceiptLine => ({ kind: "figure", label, value });
  const lines: readonly ReceiptLine[] = [
    figure("Date", receipt.date),
    figure("Computer", receipt.computer),
    figure("Start-up", receipt.start_up),
    figure("Session", receipt.session),
    figure("Computer cost", receipt.computer_cost),
    figure("Tokens in", receipt.tokens_in),
    figure("Tokens out", receipt.tokens_out),
    figure("Translation cost", receipt.translation_cost),
    { kind: "total", label: "Total", value: receipt.total },
    figure("Credits before", receipt.credits_before),
    figure("Credits after", receipt.credits_after),
  ];
  return receipt.out_of_credits ? [...lines, { kind: "note", label: "Ended because your Credits ran out" }] : lines;
}

// What a Guest's Ended says of a session that never started, by why; nothing of one that did.
const NOT_STARTED_LINES = {
  ended: "The Host ended it before it started.",
  failed: "The session couldn't start. The Host can try again.",
  started: null,
} as const;

/** @public
 * What Ended shows on `place`: the Host's, this session's Receipt once handed over, `unfolded` or not, and Start
 * another session; a Guest's, why the session never started if so, and Become a Member unless a Member already.
 */
export function endedShown(place: PlaceOf<"session_ended">):
  | {
      readonly kind: "host";
      readonly title: string;
      readonly receipt: {
        readonly unfolded: boolean;
        readonly cost: string;
        readonly creditsLeft: string;
        readonly lines: readonly ReceiptLine[];
      } | null;
      readonly start: string;
    }
  | { readonly kind: "guest"; readonly title: string; readonly line: string | null; readonly becomeMember: boolean } {
  const title = "Session ended";
  if (place.hosted === null) {
    return {
      kind: "guest",
      title,
      line: NOT_STARTED_LINES[place.notStarted ?? "started"],
      becomeMember: place.membership !== null && place.membership.kind !== "member",
    };
  }
  const receipt = place.hosted.receipt;
  return {
    kind: "host",
    title,
    receipt:
      receipt === null
        ? null
        : {
            unfolded: place.hosted.unfolded,
            cost: receipt.total,
            creditsLeft: receipt.credits_after,
            lines: receiptLines(receipt),
          },
    start: "Start another session",
  };
}
