import type { Receipt, StartStage, YourSession } from "../world/front_desk_asks";
import type { Bubble } from "../world/session_messages";
import type { RowAsk } from "./sign_in";

export type Place = AtStart | StartingUp | Joining | InSession | Ended;

export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

export type Copying = "copied" | "failed" | null;

interface OfSession {
  readonly key: string;
  readonly session: YourSession;
  readonly speaks: string | null;
  readonly invited: Invited | null;
  readonly copying: Copying;
}

interface InSession extends OfSession {
  readonly kind: "in_session";
  readonly address: string;
  readonly audioKey: string;
  readonly here: number;
  readonly conversation: ConversationPart;
  readonly menu: MenuPart;
  readonly recorder: RecorderPart;
  readonly creditsLow: boolean;
  readonly membership: Membership | null;
}

export type StartOpen = "groups" | "new_group" | "members" | "languages" | "account";

export type AccountRow = "credits" | "receipt" | "refund" | "voices" | "delete_account";

export interface AtStart {
  readonly kind: "start";
  readonly speaks: string | null;
  readonly problem: string | null;
  readonly open: StartOpen | null;
  readonly row: AccountRow | null;
  readonly member: { readonly account: number; readonly ask: Exclude<RowAsk, "hosting"> } | null;
  readonly cancelling: string | null;
}

export interface StartUpPace {
  readonly since: number;
  readonly expectedSeconds: number;
}

export interface Invited {
  readonly choosing: boolean;
}

interface OnTheWay {
  readonly pace: StartUpPace | null;
  readonly lost: RecorderPart | null;
}

export interface StartingUp extends OnTheWay, Omit<OfSession, "session"> {
  readonly kind: "starting_up";
  readonly session: YourSession | "start_tap" | "invite_link" | "kept_key";
  readonly stage: StartStage | null;
  readonly silent: boolean;
}

interface Joining extends OnTheWay, OfSession {
  readonly kind: "joining";
  readonly address: string;
}

export type RecorderPart =
  | { readonly kind: "waiting" }
  | { readonly kind: "reading" }
  | { readonly kind: "ready" }
  | { readonly kind: "record_starting" }
  | { readonly kind: "off_but_wanted"; readonly why: "not_allowed" | "failed" | "stopped" }
  | { readonly kind: "recording" };

export interface ConversationPart {
  readonly bubbles: readonly Bubble[];
  readonly names: ReadonlyMap<number, string>;
  readonly notes: readonly Note[];
  readonly naming: Naming | null;
  readonly caughtUp: boolean;
  readonly sourceLanguages: readonly string[];
  readonly corrections: number;
  readonly justCorrected: ReadonlyMap<number, JustCorrected>;
}

export interface Note {
  readonly id: number;
  readonly after: number;
  readonly text: string;
}

export interface Naming {
  readonly bubble: number;
  readonly said: string;
  readonly remember: boolean;
}

interface JustCorrected {
  readonly correction: number;
  readonly change: BubbleChange;
}

export type BubbleChange =
  | { readonly kind: "voice" }
  | { readonly kind: "words"; readonly words: ReadonlyMap<number, string> };

export type MenuRow = "language" | "mic" | "invite" | "credits" | "end" | "member";

export interface MenuPart {
  readonly out: boolean;
  readonly row: MenuRow | null;
}

export type Membership =
  | { readonly kind: "offered" }
  | { readonly kind: "asking" }
  | { readonly kind: "refused"; readonly why: string }
  | { readonly kind: "member"; readonly group: string };

interface Ended {
  readonly kind: "session_ended";
  readonly key: string;
  readonly speaks: string | null;
  readonly was: Hosted | Visited | Unseen;
}

interface WasIn {
  readonly guestKey: string;
  readonly conversation: ConversationPart;
}

export interface Hosted extends WasIn {
  readonly kind: "hosted";
  readonly endedHere: boolean;
  readonly receipt: "preparing" | "slow" | Receipt;
}

interface Visited extends WasIn {
  readonly kind: "visited";
}

interface Unseen {
  readonly kind: "unseen";
  readonly notStarted: "ended" | "failed" | null;
}

export function rowTapped(menu: MenuPart, row: MenuRow): MenuPart {
  return { ...menu, row: menu.row === row ? null : row };
}

export function hasJoined({ session, recorder }: PlaceOf<"in_session">): boolean {
  return session.hosting || recorder.kind !== "waiting";
}
