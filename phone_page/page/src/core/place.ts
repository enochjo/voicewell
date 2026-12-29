import type { AccountId, HostKey, PageKey, Ready, StartStage, YourSession } from "../wire/front_desk_asks";
import type { AudioKey, Language } from "../wire/session_messages";
import { type Copying, nothingCopied } from "./copying";
import { connectionAddress, type Effect } from "./effect";
import type { AccountRow, MenuRow, StartOpen } from "./happening";
import { type Invited, invitedFirst } from "./invited";
import { type Beginning, changes, type Into, machine, movesOrBegins, type StateOf, type StepTo } from "./machine";
import { type Membership, membershipOffered } from "./offer";
import { type SessionWas, wasHosted, wasUnseen, wasVisited } from "./over";
import { isUnasked, type RecorderPart, recorderOnceLost, recorderWaiting } from "./recorder";
import { nothingAsked, type RowAsk, rowTurnedTo } from "./row_ask";
import { type ConversationPart, nothingSaid } from "./said";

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

interface AtStart {
  readonly kind: "start";
  readonly speaks: Language | null;
  readonly problem: string | null;
  readonly open: StartOpen | null;
  readonly row: AccountRow | null;
  readonly member: RowAsk<AccountId> | null;
  readonly cancelling: HostKey | null;
}

export interface StartUpPace {
  readonly since: number;
  readonly expectedSeconds: number;
}

interface OnTheWay {
  readonly pace: StartUpPace | "reconnecting" | null;
  readonly recorder: RecorderPart;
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

export interface MenuPart {
  readonly out: boolean;
  readonly row: MenuRow | null;
}

interface Ended {
  readonly kind: "session_ended";
  readonly speaks: Language | null;
  readonly was: SessionWas;
}

const lettingGo: Effect = { kind: "let_go", connection: "text" };

const { begins, goes } = machine<Where, PlaceLeadsTo, "start" | "starting_up">({
  start: [],
  starting_up: [],
  joining: [lettingGo],
  in_session: [lettingGo],
  session_ended: [],
});

const NOTHING_OPEN = { open: null, row: null, member: null } as const;

export function openedAtStart(speaks: Language | null): Beginning<PlaceOf<"start">> {
  return begins({ ...NOTHING_OPEN, kind: "start", speaks, problem: null, cancelling: null }, []);
}

type Back = Pick<AtStart, "problem" | "cancelling">;

export function atStart(
  from: LeadsPlaceTo<"start">,
  { problem, cancelling }: Back,
  effects: readonly Effect[],
): StepTo<PlaceOf<"start">> {
  return goes(from, { ...NOTHING_OPEN, kind: "start", speaks: from.speaks, problem, cancelling }, effects);
}

export function signedOutOn(from: PlaceOf<"start">): StepTo<PlaceOf<"start">> {
  return changes(from, { ...NOTHING_OPEN, problem: null }, []);
}

export function memberOpened(from: PlaceOf<"start">, account: AccountId): StepTo<PlaceOf<"start">> {
  const member = movesOrBegins(from.member, (was) => rowTurnedTo(was, account), nothingAsked(account));
  return changes(from, { member }, []);
}

const NOTHING_KNOWN = { stage: null, invited: null, silent: false } as const;

export function openedStartingUp(
  known: Pick<StartingUp, "speaks" | "key"> & { readonly session: "invite_link" | "kept_key" },
  effects: readonly Effect[],
): Beginning<PlaceOf<"starting_up">> {
  const invited = known.session === "invite_link" ? invitedFirst : null;
  const parts = { copying: nothingCopied, recorder: recorderWaiting, invited };
  return begins({ ...NOTHING_KNOWN, ...parts, ...known, kind: "starting_up", pace: null }, effects);
}

type AskedWith = Pick<StartingUp, "speaks" | "key" | "session" | "pace">;

export function startingUp(
  from: PlaceOf<"start">,
  known: AskedWith,
  effects: readonly Effect[],
): StepTo<PlaceOf<"starting_up">> {
  const parts = { copying: nothingCopied, recorder: recorderWaiting };
  return goes(from, { ...NOTHING_KNOWN, ...parts, ...known, kind: "starting_up" }, effects);
}

export function startingAgain(
  from: PlaceOf<"joining" | "in_session">,
  effects: readonly Effect[],
): StepTo<PlaceOf<"starting_up">> {
  const { speaks, key, session, invited, copying, recorder } = from;
  const known = { speaks, key, session, invited, copying, recorder: recorderOnceLost(recorder) };
  return goes(from, { ...NOTHING_KNOWN, ...known, kind: "starting_up", pace: "reconnecting" }, effects);
}

export function joiningOf(from: PlaceOf<"starting_up">, { session, address }: Ready): StepTo<PlaceOf<"joining">> {
  const { key, speaks, invited, copying, pace, recorder } = from;
  const known = { key, speaks, invited, copying, pace, recorder, session, address };
  return goes(from, { ...known, kind: "joining" }, [
    {
      kind: "connect",
      connection: "text",
      address: connectionAddress("text", address),
      first: { kind: "arrived", key },
    },
  ]);
}

const menuShut: MenuPart = { out: false, row: null };

export function inSession(from: PlaceOf<"joining">, audioKey: AudioKey): StepTo<PlaceOf<"in_session">> {
  const { key, speaks, invited, copying, recorder, session, address } = from;
  const known = { key, speaks, invited, copying, recorder, session, address };
  return goes(
    from,
    {
      ...known,
      kind: "in_session",
      audioKey,
      conversation: nothingSaid,
      menu: menuShut,
      here: 0,
      creditsLow: false,
      membership: session.hosting ? null : membershipOffered,
    },
    hasJoined(from) && speaks !== null ? [speaking(speaks)] : [],
  );
}

const overOn = ({ speaks }: LeadsPlaceTo<"session_ended">) => ({ kind: "session_ended", speaks }) as const;

export function endedUnseen(
  from: PlaceOf<"starting_up">,
  notStarted: Parameters<typeof wasUnseen>[0],
  effects: readonly Effect[],
): StepTo<PlaceOf<"session_ended">> {
  return goes(from, { ...overOn(from), was: wasUnseen(notStarted) }, effects);
}

export function endedVisiting(
  from: PlaceOf<"in_session">,
  effects: readonly Effect[],
): StepTo<PlaceOf<"session_ended">> {
  return goes(from, { ...overOn(from), was: wasVisited(wasIn(from)) }, effects);
}

export function endedHosting(
  from: PlaceOf<"in_session">,
  { key, endedHere }: Pick<Parameters<typeof wasHosted>[0], "key" | "endedHere">,
  effects: readonly Effect[],
): StepTo<PlaceOf<"session_ended">> {
  const was = wasHosted({ ...wasIn(from), key, endedHere });
  return goes(from, { ...overOn(from), was }, effects);
}

const wasIn = ({ session, conversation }: PlaceOf<"in_session">) => ({ guestKey: session.guest_key, conversation });

export function speaking(language: Language): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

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

export function opensMembers(open: StartOpen | null): boolean {
  switch (open) {
    case "members":
      return true;
    case "groups":
    case "new_group":
    case "languages":
    case "account":
    case null:
      return false;
  }
}

export function sessionTold(session: StartingUp["session"]): YourSession | null {
  switch (session) {
    case "start_tap":
    case "invite_link":
    case "kept_key":
      return null;
  }
  return session;
}

export function hasJoined({ session, recorder }: PlaceOf<"joining" | "in_session">): boolean {
  return session.hosting || !isUnasked(recorder);
}

export function rowOpen(place: Place): AccountRow | null {
  switch (place.kind) {
    case "start":
      return place.row;
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return null;
  }
}
