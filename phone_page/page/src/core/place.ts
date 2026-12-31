import type { Member, Receipt, StartStage, VoiceInGroup, YourSession } from "../wire/front_desk_asks";
import type { GuestKey, HostKey, SessionKey } from "../wire/keys";
import type { AudioKey, Bubble, LanguageCode, TurnId, VoiceNumber } from "../wire/session_messages";

export type Place = AtStart | StartingUp | Joining | InSession | Ended;

export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

export type Copying = "copied" | "failed" | null;

interface OfSession {
  readonly session: YourSession;
  readonly speaks: LanguageCode | null;
  readonly invited: Invited | null;
  readonly copying: Copying;
}

interface InSession extends OfSession {
  readonly kind: "in_session";
  readonly address: string;
  readonly audioKey: AudioKey;
  readonly here: number;
  readonly conversation: ConversationPart;
  readonly menu: MenuPart;
  readonly recorder: RecorderPart;
  readonly creditsLow: boolean;
  readonly membership: Membership | null;
}

export type StartOpen = "groups" | "new_group" | "languages" | "account" | "models";

export type AccountRow = "credits" | "receipt" | "refund" | "remembered" | "delete_account";

export type Removable =
  | { readonly kind: "remove_member" | "leave_group" | "delete_group"; readonly member: Member }
  | { readonly kind: "delete_voice"; readonly voice: VoiceInGroup };

interface Removal {
  readonly of: Removable;
  readonly stage: "waiting" | "asking" | "unreached";
}

export interface AtStart {
  readonly kind: "start";
  readonly speaks: LanguageCode | null;
  readonly problem: string | null;
  readonly open: StartOpen | null;
  readonly row: AccountRow | null;
  readonly removal: Removal | null;
  readonly cards: boolean;
  readonly cancelling: HostKey | null;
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

type Unheard =
  | { readonly kind: "start_tap"; readonly host_key: HostKey }
  | { readonly kind: "invite_link"; readonly guest_key: GuestKey }
  | { readonly kind: "kept_key"; readonly key: SessionKey };

export interface StartingUp extends OnTheWay, Omit<OfSession, "session"> {
  readonly kind: "starting_up";
  readonly session: Unheard | YourSession;
  readonly stage: StartStage | null;
  readonly silent: boolean;
}

interface Joining extends OnTheWay, OfSession {
  readonly kind: "joining";
  readonly address: string;
}

export type RecorderPart =
  | { readonly kind: "waiting" }
  | { readonly kind: "ready" }
  | { readonly kind: "record_starting" }
  | { readonly kind: "off_but_wanted"; readonly why: "not_allowed" | "failed" | "stopped" }
  | { readonly kind: "recording" };

export interface ConversationPart {
  readonly bubbles: readonly Bubble[];
  readonly saidBy: ReadonlyMap<TurnId, VoiceNumber | null>;
  readonly names: ReadonlyMap<VoiceNumber, string>;
  readonly notes: readonly Note[];
  readonly naming: Naming | null;
  readonly caughtUp: boolean;
  readonly translated: boolean;
  readonly corrections: number;
  readonly justCorrected: ReadonlyMap<TurnId, number>;
  readonly originalsShown: ReadonlySet<TurnId>;
}

export interface Note {
  readonly id: number;
  readonly after: number;
  readonly text: string;
}

export interface Naming {
  readonly bubble: TurnId;
  readonly remember: boolean;
}

export type MenuRow = "language" | "mic" | "invite" | "credits" | "end" | "member";

export interface MenuPart {
  readonly out: boolean;
  readonly row: Exclude<MenuRow, "mic"> | null;
}

export type Membership =
  | { readonly kind: "offered" }
  | { readonly kind: "asking" }
  | { readonly kind: "refused"; readonly why: string }
  | { readonly kind: "member"; readonly group: string };

interface Ended {
  readonly kind: "session_ended";
  readonly speaks: LanguageCode | null;
  readonly was: Hosted | Visited | Unseen;
}

interface WasIn {
  readonly guestKey: GuestKey;
  readonly conversation: ConversationPart;
}

export interface Hosted extends WasIn {
  readonly kind: "hosted";
  readonly hostKey: HostKey;
  readonly endedHere: boolean;
  readonly receipt: "preparing" | "slow" | Receipt | null;
}

interface Visited extends WasIn {
  readonly kind: "visited";
}

interface Unseen {
  readonly kind: "unseen";
  readonly notStarted: "ended" | "failed" | null;
}

export function rowTapped(menu: MenuPart, row: Exclude<MenuRow, "mic">): MenuPart {
  return { ...menu, row: menu.row === row ? null : row };
}

export function hasJoined({ session, recorder }: PlaceOf<"in_session">): boolean {
  return session.kind === "hosting" || recorder.kind !== "waiting";
}

export function isHeardOf(session: StartingUp["session"]): session is YourSession {
  return session.kind === "hosting" || session.kind === "visiting";
}

export function keyOf(session: StartingUp["session"]): SessionKey {
  switch (session.kind) {
    case "start_tap":
    case "hosting":
      return session.host_key;
    case "invite_link":
    case "visiting":
      return session.guest_key;
    case "kept_key":
      return session.key;
  }
}

export function hostKeyOf(session: StartingUp["session"]): HostKey | null {
  return session.kind === "start_tap" || session.kind === "hosting" ? session.host_key : null;
}
