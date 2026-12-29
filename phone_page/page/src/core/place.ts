import type { AccountId, GuestKey, HostKey, Ready, StartStage, YourSession } from "../wire/front_desk_asks";
import type { Bubble, TurnId, VoiceNumber } from "../wire/session_messages";
import { type Into, machine, type StateOf } from "./machine";
import type { Membership } from "./offer";
import type { ReceiptPart } from "./receipt";
import type { RecorderPart } from "./recorder";
import type { RowAsk } from "./sign_in";

type Where = AtStart | StartingUp | Joining | InSession | Ended;

export interface PlaceLeadsTo {
  readonly start: "start" | "starting_up";
  readonly starting_up: "start" | "starting_up" | "joining" | "session_ended";
  readonly joining: "start" | "starting_up" | "joining" | "in_session";
  readonly in_session: "starting_up" | "in_session" | "session_ended";
  readonly session_ended: "start" | "session_ended";
}

export type Place = StateOf<Where>;

export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

export type LeadsPlaceTo<Kind extends Place["kind"]> = PlaceOf<Into<PlaceLeadsTo, Kind>>;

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

interface AtStart {
  readonly kind: "start";
  readonly speaks: string | null;
  readonly problem: string | null;
  readonly open: StartOpen | null;
  readonly row: AccountRow | null;
  readonly member: { readonly account: AccountId; readonly ask: Exclude<RowAsk, "hosting"> } | null;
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

interface StartingUp extends OnTheWay, Omit<OfSession, "session"> {
  readonly kind: "starting_up";
  readonly session: YourSession | "start_tap" | "invite_link" | "kept_key";
  readonly stage: StartStage | null;
  readonly silent: boolean;
}

interface Joining extends OnTheWay, OfSession {
  readonly kind: "joining";
  readonly address: string;
}

export interface ConversationPart {
  readonly bubbles: readonly Bubble[];
  readonly saidBy: ReadonlyMap<TurnId, VoiceNumber | null>;
  readonly names: ReadonlyMap<VoiceNumber, string>;
  readonly notes: readonly Note[];
  readonly naming: Naming | null;
  readonly caughtUp: boolean;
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
  readonly row: MenuRow | null;
}

interface Ended {
  readonly kind: "session_ended";
  readonly key: string;
  readonly speaks: string | null;
  readonly was: Hosted | Visited | Unseen;
}

interface WasIn {
  readonly guestKey: GuestKey;
  readonly conversation: ConversationPart;
}

export interface Hosted extends WasIn {
  readonly kind: "hosted";
  readonly endedHere: boolean;
  readonly receipt: ReceiptPart;
}

interface Visited extends WasIn {
  readonly kind: "visited";
}

interface Unseen {
  readonly kind: "unseen";
  readonly notStarted: "ended" | "failed" | null;
}

const { begins, goes } = machine<Where, PlaceLeadsTo, "start" | "starting_up">();

const NOTHING_OPEN = { open: null, row: null, member: null, cancelling: null } as const;

export function openedAtStart(speaks: string | null): PlaceOf<"start"> {
  return begins({ ...NOTHING_OPEN, kind: "start", speaks, problem: null });
}

export function atStart(from: LeadsPlaceTo<"start">, problem: string | null): PlaceOf<"start"> {
  return goes(from, { ...NOTHING_OPEN, kind: "start", speaks: from.speaks, problem });
}

type KnownStartingUp = Pick<StartingUp, "speaks" | "key" | "session"> & Partial<Omit<StartingUp, "kind">>;

const NOTHING_KNOWN = { stage: null, pace: null, invited: null, lost: null, silent: false, copying: null } as const;

export function openedStartingUp(known: KnownStartingUp): PlaceOf<"starting_up"> {
  return begins({ ...NOTHING_KNOWN, ...known, kind: "starting_up" });
}

export function startingUp(from: LeadsPlaceTo<"starting_up">, known: KnownStartingUp): PlaceOf<"starting_up"> {
  return goes(from, { ...NOTHING_KNOWN, ...known, kind: "starting_up" });
}

export function joiningOf(from: PlaceOf<"starting_up">, { session, address }: Ready): PlaceOf<"joining"> {
  const { key, speaks, invited, copying, pace, lost } = from;
  return goes(from, { kind: "joining", key, speaks, invited, copying, pace, lost, session, address });
}

type LetInWith = Pick<InSession, "audioKey" | "conversation" | "menu" | "recorder" | "membership">;

export function inSession(from: PlaceOf<"joining">, letInWith: LetInWith): PlaceOf<"in_session"> {
  const { key, speaks, invited, copying, session, address } = from;
  const known = { key, speaks, invited, copying, session, address };
  return goes(from, { ...known, ...letInWith, kind: "in_session", here: 0, creditsLow: false });
}

export function endedAs(from: LeadsPlaceTo<"session_ended">, was: Ended["was"]): PlaceOf<"session_ended"> {
  const { key, speaks } = from;
  return goes(from, { kind: "session_ended", key, speaks, was });
}

export function rowTapped(menu: MenuPart, row: MenuRow): MenuPart {
  return { ...menu, row: menu.row === row ? null : row };
}

export function hasJoined({ session, recorder }: PlaceOf<"in_session">): boolean {
  return session.hosting || recorder.kind !== "waiting";
}
