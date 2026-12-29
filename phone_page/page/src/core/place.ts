import type { AccountId, GuestKey, HostKey, PageKey, Ready, StartStage, YourSession } from "../wire/front_desk_asks";
import type { AudioKey, Bubble, Language, TurnId, VoiceNumber } from "../wire/session_messages";
import { type Beginning, begun, type Into, machine, type StateOf } from "./machine";
import { type Membership, membershipOffered } from "./offer";
import { type ReceiptPart, receiptPreparing } from "./receipt";
import { type RecorderPart, recorderWaiting } from "./recorder";
import { nothingAsked, type RowAsk } from "./row_ask";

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
  readonly key: PageKey;
  readonly session: YourSession;
  readonly speaks: Language | null;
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

export type StartOpen = "groups" | "new_group" | "members" | "languages" | "account";

export type AccountRow = "credits" | "receipt" | "refund" | "voices" | "delete_account";

interface AtStart {
  readonly kind: "start";
  readonly speaks: Language | null;
  readonly problem: string | null;
  readonly open: StartOpen | null;
  readonly row: AccountRow | null;
  readonly member: MemberOpen | null;
  readonly cancelling: HostKey | null;
}

export interface MemberOpen {
  readonly account: AccountId;
  readonly ask: RowAsk;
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
  readonly caughtUp: OnceCaughtUp | null;
  readonly corrections: number;
  readonly justCorrected: ReadonlyMap<TurnId, number>;
  readonly originalsShown: ReadonlySet<TurnId>;
}

export interface Note {
  readonly id: number;
  readonly after: TurnId | null;
  readonly text: string;
}

interface OnceCaughtUp {
  readonly naming: Naming | null;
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
  readonly key: PageKey;
  readonly speaks: Language | null;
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

export interface Unseen {
  readonly kind: "unseen";
  readonly notStarted: "ended" | "failed" | null;
}

const { begins, goes } = machine<Where, PlaceLeadsTo, "start" | "starting_up">();

const NOTHING_OPEN = { open: null, row: null, member: null, cancelling: null } as const;

export function openedAtStart(speaks: Language | null): Beginning<PlaceOf<"start">> {
  return begins({ ...NOTHING_OPEN, kind: "start", speaks, problem: null });
}

export function atStart(from: LeadsPlaceTo<"start">, problem: string | null): PlaceOf<"start"> {
  return goes(from, { ...NOTHING_OPEN, kind: "start", speaks: from.speaks, problem });
}

export function signedOutOn(from: PlaceOf<"start">): PlaceOf<"start"> {
  const { speaks, cancelling } = from;
  return goes(from, { ...NOTHING_OPEN, kind: "start", speaks, problem: null, cancelling });
}

export function memberOpened(from: PlaceOf<"start">, account: AccountId): PlaceOf<"start"> {
  return goes(from, { ...from, member: { account, ask: begun(nothingAsked) } });
}

const NOTHING_KNOWN = { stage: null, pace: null, invited: null, lost: null, silent: false, copying: null } as const;

type OpenedWith = Pick<StartingUp, "speaks" | "key" | "session" | "invited">;

export function openedStartingUp(known: OpenedWith): Beginning<PlaceOf<"starting_up">> {
  return begins({ ...NOTHING_KNOWN, ...known, kind: "starting_up" });
}

type AskedWith = Pick<StartingUp, "speaks" | "key" | "session" | "pace">;

export function startingUp(from: PlaceOf<"start" | "starting_up">, known: AskedWith): PlaceOf<"starting_up"> {
  return goes(from, { ...NOTHING_KNOWN, ...known, kind: "starting_up" });
}

type OnceLost = (recorder: RecorderPart) => RecorderPart;

export function startingAgain(from: PlaceOf<"joining" | "in_session">, onceLost: OnceLost): PlaceOf<"starting_up"> {
  const { speaks, key, session, invited, copying } = from;
  const was = from.kind === "joining" ? from.lost : from.recorder;
  return goes(from, {
    ...NOTHING_KNOWN,
    kind: "starting_up",
    speaks,
    key,
    session,
    invited,
    copying,
    lost: was === null ? begun(recorderWaiting) : onceLost(was),
  });
}

export function joiningOf(from: PlaceOf<"starting_up">, { session, address }: Ready): PlaceOf<"joining"> {
  const { key, speaks, invited, copying, pace, lost } = from;
  return goes(from, { kind: "joining", key, speaks, invited, copying, pace, lost, session, address });
}

type LetInWith = Pick<InSession, "audioKey" | "conversation" | "menu">;

export function inSession(from: PlaceOf<"joining">, letInWith: LetInWith): PlaceOf<"in_session"> {
  const { key, speaks, invited, copying, session, address, lost } = from;
  const known = { key, speaks, invited, copying, session, address };
  return goes(from, {
    ...known,
    ...letInWith,
    kind: "in_session",
    here: 0,
    creditsLow: false,
    recorder: lost ?? begun(recorderWaiting),
    membership: session.hosting ? null : begun(membershipOffered),
  });
}

const overOn = ({ key, speaks }: LeadsPlaceTo<"session_ended">) => ({ kind: "session_ended", key, speaks }) as const;

export function endedUnseen(from: PlaceOf<"starting_up">, notStarted: Unseen["notStarted"]): PlaceOf<"session_ended"> {
  return goes(from, { ...overOn(from), was: { kind: "unseen", notStarted } });
}

export function endedVisiting(from: PlaceOf<"in_session">): PlaceOf<"session_ended"> {
  return goes(from, { ...overOn(from), was: { ...wasIn(from), kind: "visited" } });
}

export function endedHosting(
  from: PlaceOf<"in_session">,
  { endedHere }: Pick<Hosted, "endedHere">,
): PlaceOf<"session_ended"> {
  return goes(from, {
    ...overOn(from),
    was: { ...wasIn(from), kind: "hosted", endedHere, receipt: begun(receiptPreparing) },
  });
}

const wasIn = ({ session, conversation }: PlaceOf<"in_session">): WasIn => ({
  guestKey: session.guest_key,
  conversation,
});

export function sessionOn(place: Place): PlaceOf<"in_session"> | null {
  switch (place.kind) {
    case "in_session":
      return place;
    case "start":
    case "starting_up":
    case "joining":
    case "session_ended":
      return null;
  }
}

export const isOnMembers = ({ open }: PlaceOf<"start">): boolean => open === "members";

export function sessionTold(session: StartingUp["session"]): YourSession | null {
  switch (session) {
    case "start_tap":
    case "invite_link":
    case "kept_key":
      return null;
  }
  return session;
}

export function seenIn(was: Ended["was"]): Hosted | Visited | null {
  switch (was.kind) {
    case "hosted":
    case "visited":
      return was;
    case "unseen":
      return null;
  }
}

export function rowTapped(menu: MenuPart, row: MenuRow): MenuPart {
  return { ...menu, row: menu.row === row ? null : row };
}

export function hasJoined({ session, recorder }: PlaceOf<"in_session">): boolean {
  return session.hosting || recorder.kind !== "waiting";
}
