// Where the Phone page stands: each Place at each of its steps, with all it keeps to do next.
import type { PhoneRecorder } from "../world/phone_link";
import type { ConversationPart } from "./conversation";
import type { Receipt } from "./receipt";

/** One of the page's Phone connections, by name. */
export type Connection = "text" | "audio";

/** @public
 * What the page shows, with what it keeps to do next. Of the glossary's three Places, Start is `start`. You're invited is
 * any place whose `invited` has the Group's name. The session is the rest.
 */
export type Place =
  | {
      readonly kind: "start";
      // The Target language chosen, or null for none yet.
      readonly speaks: string | null;
      // Why the last tap on Start session started none, in words.
      readonly problem: string | null;
      // What its panel is open on, null while shut.
      readonly open: StartOpen | null;
      // The Account's open row, kept while the panel is shut.
      readonly row: AccountRow | null;
      // The Host mark of the last start or session, until the Front desk says it is ending. Nothing starts till then.
      readonly cancelling: string | null;
    }
  // The page asks the Front desk how the start is going, until it is sent in.
  | ({
      readonly kind: "starting_up";
      // How far the start has got, null until the Front desk says.
      readonly stage: StartUpStage | null;
      // Whether the Front desk has been silent long enough to say it can't be reached.
      readonly silent: boolean;
    } & OnItsWay)
  // Sent in, the page waits for the session at `sessionAddress` to let it in.
  | ({
      readonly kind: "joining";
      readonly sessionAddress: string;
      readonly membership: Membership | null;
    } & OnItsWay)
  | ({
      readonly kind: "in_session";
      // Where its audio connection opens.
      readonly audioAddress: string;
      readonly groupName: string;
      // How many Phones are in it, 0 until told.
      readonly here: number;
      readonly conversation: ConversationPart;
      readonly menu: MenuPart;
      readonly recorder: RecorderPart;
      // Whether the Host's Credits are low; a Guest's page is never told.
      readonly creditsLow: boolean;
      readonly membership: Membership | null;
    } & OfSession)
  // The session is over for everyone.
  | {
      readonly kind: "session_ended";
      readonly speaks: string | null;
      // What the Host's page waits on, null on a Guest's.
      readonly hosted: {
        readonly mark: string;
        // Whether its Host ended it on this page. Until its Receipt comes it may go on, as the Front desk may not know.
        readonly endedHere: boolean;
        // Its Receipt, once it came: until then being prepared, or slow, long in coming.
        readonly receipt: "preparing" | "slow" | Receipt;
      } | null;
      readonly membership: Membership | null;
      // Why the session never started, on an early Guest's page.
      readonly notStarted: "ended" | "failed" | null;
      // Its conversation and Invite link as they last were, null on a page that was never in it.
      readonly conversation: ConversationPart | null;
      readonly inviting: Inviting | null;
    };

// What a page keeps of its session, from the first ask about it until the session ends.
interface OfSession {
  // What gets the page into the session, now and again: the Host mark, or a Guest's.
  readonly mark: string;
  // Whether this is the Host's page. A page reopened with its mark says no until it is told.
  readonly hosting: boolean;
  // The language its person reads in, null until one is chosen.
  readonly speaks: string | null;
  // Null until the Front desk first answers.
  readonly inviting: Inviting | null;
  // You're invited, on a Guest's page yet to tap Join session.
  readonly invited: Invited | null;
}

// What it keeps besides, while it isn't in the session.
interface OnItsWay extends OfSession {
  // Null when there was no start to wait for.
  readonly pace: StartUpPace | null;
  // Once its connection has dropped, the recorder it comes back with.
  readonly lost: RecorderPart | null;
}

/** @public The places of kind `Kind`, with what each of those keeps. */
export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

/** The session's Invite link: the Session address and the `invite` it carries. It is `copied` for a moment after Copy link. */
export interface Inviting {
  readonly sessionAddress: string;
  readonly invite: string;
  readonly copied: boolean;
}

/** What You're invited holds: the Group's name, null until told, and whether its languages are open to choose from. */
export interface Invited {
  readonly groupName: string | null;
  readonly choosing: boolean;
}

// The session a Guest's page is in, shown by its Session address and the invite it arrived with.
interface GuestOf {
  readonly sessionAddress: string;
  readonly invite: string;
}

/** How a Guest stands with the Group of the session it is `of`. A refused one, `why` in words, may ask again. The Host's page has none. */
export type Membership =
  | { readonly kind: "offered"; readonly of: GuestOf }
  | { readonly kind: "asking"; readonly of: GuestOf }
  | { readonly kind: "refused"; readonly of: GuestOf; readonly why: string }
  | { readonly kind: "member"; readonly of: GuestOf; readonly name: string };

/** @public What Start's one panel opens on. */
export type StartOpen = "groups" | "new_group" | "languages" | "account";

/** @public A row of the Account that opens in place. */
export type AccountRow = "credits" | "receipt" | "refund" | "delete_account";

/** @public A row of a session's Menu that opens in place. */
export type MenuRow = "language" | "invite" | "credits" | "end" | "member";

/** The Menu: whether it is `out`, and its open `row`, kept while it is in. */
export interface MenuPart {
  readonly out: boolean;
  readonly row: MenuRow | null;
}

/** One Group the Host may start a session for. */
export interface GroupShown {
  readonly id: string;
  readonly name: string;
}

/** How far a start has got: the GPU isn't running yet, or its session is setting up. */
export type StartUpStage = "getting_a_gpu" | "setting_up";

/** How fast a start-up is taken to go: when it began, by the page's own clock in seconds, and how long it should take. */
export interface StartUpPace {
  readonly since: number;
  readonly expectedSeconds: number;
}

/** The recorder's part of the page in a session. */
export type RecorderPart =
  // Its person has yet to tap Join session, which starts the mic: iPhone lets a page use the mic only after a tap.
  | { readonly kind: "waiting" }
  // The mic is off.
  | { readonly kind: "ready" }
  // The person tapped to record, and the mic and the audio connection are opening.
  | { readonly kind: "record_starting" }
  // The mic is off though its person turned it on: it couldn't be opened, or was on as the connection dropped.
  | { readonly kind: "off_but_wanted" }
  | { readonly kind: "recording"; readonly recorder: PhoneRecorder };

/** Start, its panel shut, speaking `speaks`; saying `problem`, why a session couldn't start, if one couldn't. */
export function atStart(speaks: string | null, problem: string | null = null): PlaceOf<"start"> {
  return { kind: "start", speaks, problem, open: null, row: null, cancelling: null };
}

/** Whether the page has joined: the Host's as it is let in, a Guest's by its tap on Join session. */
export function hasJoined({ hosting, recorder }: PlaceOf<"in_session">): boolean {
  return hosting || recorder.kind !== "waiting";
}

/** Whether the person has the mic on, or coming on. */
export function micWanted({ kind }: RecorderPart): boolean {
  return kind === "record_starting" || kind === "recording";
}
