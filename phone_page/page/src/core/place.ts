import type { AccountId, HostKey, PageKey, Ready } from "../wire/front_desk_asks";
import type { AudioKey, HostsCredits, Language, PeopleHere } from "../wire/session_messages";
import { type Copying, nothingCopied } from "./copying";
import { connectionAddress, type EffectOnEntering, type TellsSession } from "./effect";
import type { Asked } from "./front_desk";
import type { AccountRow, MenuRow, StartOpen } from "./happening";
import { type Invited, invitedFirst, notInvited } from "./invited";
import { type LastBegun, type LastSession, lastForgotten, lastSettled } from "./last_session";
import { type Beginning, changes, type HoldsOpen, machine, type Opens, type StateOf, type StepTo } from "./machine";
import { type MenuOut, menuInAtFirst } from "./menu_out";
import { type Naming, namingShutAtFirst } from "./naming";
import { type Membership, membershipOffered, membershipOfHost } from "./offer";
import { type SessionWas, wasEndedHere, wasHosted, wasUnseen, wasVisited } from "./over";
import { type Pace, paceOfFirstStart, paceUntold, reconnectingAtOnce, reconnectingFrom } from "./pace";
import { awaitingAnswer, type Patience } from "./patience";
import { isUnasked, type RecorderOff, type RecorderPart, recorderOnceLost, recorderWaiting } from "./recorder";
import { noRowOpen, openIn, type RowOpen, rowShut } from "./row_open";
import { type ConversationPart, nothingSaid } from "./said";
import { knownAgain, knownByInviteLink, knownByKeptKey, knownByStartTap, type SessionKnown } from "./session_known";

interface AtStart {
  readonly kind: "start";
  readonly speaks: Language | null;
  readonly last: LastSession;
  readonly open: RowOpen<StartOpen>;
  readonly row: RowOpen<AccountRow>;
  readonly member: RowOpen<AccountId, "remove_member">;
}

interface OfSession {
  readonly key: PageKey;
  readonly speaks: Language | null;
  readonly invited: Invited;
  readonly copying: Copying;
}

interface StartingUp extends OfSession {
  readonly kind: "starting_up";
  readonly recorder: RecorderOff;
  readonly known: SessionKnown;
  readonly patience: Patience;
  readonly pace: Pace;
}

interface Joining extends OfSession {
  readonly kind: "joining";
  readonly recorder: RecorderOff;
  readonly ready: Ready;
  readonly pace: Pace;
}

interface InSession extends OfSession {
  readonly kind: "in_session";
  readonly ready: Ready;
  readonly audioKey: AudioKey;
  readonly here: PeopleHere | null;
  readonly credits: HostsCredits | null;
  readonly conversation: ConversationPart;
  readonly naming: Naming;
  readonly recorder: RecorderPart;
  readonly menu: MenuOut;
  readonly row: RowOpen<MenuRow>;
  readonly membership: Membership;
}

interface Ended {
  readonly kind: "session_ended";
  readonly speaks: Language | null;
  readonly conversation: ConversationPart;
  readonly was: SessionWas;
}

type Where = AtStart | StartingUp | Joining | InSession | Ended;

export interface PlaceLeadsTo {
  readonly start: "starting_up";
  readonly starting_up: "start" | "joining" | "session_ended";
  readonly joining: "start" | "starting_up" | "in_session";
  readonly in_session: "starting_up" | "session_ended";
  readonly session_ended: "start";
}

interface PlaceHolds {
  readonly joining: Opens<"text">;
  readonly in_session: HoldsOpen<"text">;
}

export type Place = StateOf<Where, PlaceLeadsTo, PlaceHolds>;

export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

const { begins, goes } = machine<Where, PlaceLeadsTo, "start" | "starting_up", PlaceHolds>({
  joining: "text",
  in_session: "text",
});

const nothingOpen = () => ({
  open: noRowOpen<StartOpen>(),
  row: noRowOpen<AccountRow>(),
  member: noRowOpen<AccountId, "remove_member">(),
});

export function openedAtStart(speaks: Language | null): Beginning<PlaceOf<"start">> {
  return begins({ ...nothingOpen(), kind: "start", speaks, last: lastSettled }, []);
}

export function atStart(
  from: PlaceOf<"starting_up" | "joining" | "session_ended">,
  last: LastBegun,
  effects: readonly EffectOnEntering[],
): StepTo<PlaceOf<"start">> {
  return goes(from, { ...nothingOpen(), kind: "start", speaks: from.speaks, last }, effects);
}

export function signedOutOn(from: PlaceOf<"start">): StepTo<PlaceOf<"start">> {
  const { open, row, member, last } = from;
  return changes(
    from,
    { open: rowShut(open), row: rowShut(row), member: rowShut(member), last: lastForgotten(last) },
    [],
  );
}

type Opened = Pick<StartingUp, "speaks" | "key">;

const partsAtFirst = { copying: nothingCopied, recorder: recorderWaiting, patience: awaitingAnswer } as const;

export function openedByInviteLink(
  known: Opened,
  effects: readonly EffectOnEntering[],
): Beginning<PlaceOf<"starting_up">> {
  const parts = { ...partsAtFirst, invited: invitedFirst, known: knownByInviteLink, pace: paceUntold };
  return begins({ ...parts, ...known, kind: "starting_up" }, effects);
}

export function openedByKeptKey(
  known: Opened,
  effects: readonly EffectOnEntering[],
): Beginning<PlaceOf<"starting_up">> {
  const parts = { ...partsAtFirst, invited: notInvited, known: knownByKeptKey, pace: paceUntold };
  return begins({ ...parts, ...known, kind: "starting_up" }, effects);
}

export function startingUp(
  from: PlaceOf<"start">,
  { start, speaks, at }: Pick<Opened, "speaks"> & { readonly start: Asked<"start_session">; readonly at: number },
  effects: readonly EffectOnEntering[],
): StepTo<PlaceOf<"starting_up">> {
  const parts = { ...partsAtFirst, invited: notInvited, known: knownByStartTap(start), pace: paceOfFirstStart(at) };
  return goes(from, { ...parts, key: start.host_key, speaks, kind: "starting_up" }, effects);
}

const keptOnceLost = ({ speaks, key, invited, copying, ready, recorder }: PlaceOf<"joining" | "in_session">) =>
  ({
    kind: "starting_up",
    speaks,
    key,
    invited,
    copying,
    recorder: recorderOnceLost(recorder),
    known: knownAgain(ready.session),
    patience: awaitingAnswer,
  }) as const;

export function startingAgain(
  from: PlaceOf<"joining" | "in_session">,
  effects: readonly EffectOnEntering[],
): StepTo<PlaceOf<"starting_up">> {
  switch (from.kind) {
    case "joining":
      return goes(from, { ...keptOnceLost(from), pace: reconnectingFrom(from.pace) }, effects);
    case "in_session":
      return goes(from, { ...keptOnceLost(from), pace: reconnectingAtOnce }, effects);
  }
}

export function joiningOf(from: PlaceOf<"starting_up">, ready: Ready): StepTo<PlaceOf<"joining">> {
  const { key, speaks, invited, copying, pace, recorder } = from;
  return goes(from, { kind: "joining", key, speaks, invited, copying, pace, recorder, ready }, [
    {
      kind: "connect",
      connection: "text",
      address: connectionAddress("text", ready.address),
      first: { kind: "arrived", key },
    },
  ]);
}

export function inSession(from: PlaceOf<"joining">, audioKey: AudioKey): StepTo<PlaceOf<"in_session">> {
  const { key, speaks, invited, copying, recorder, ready } = from;
  return goes(
    from,
    {
      ...{ key, speaks, invited, copying, recorder, ready, audioKey },
      kind: "in_session",
      conversation: nothingSaid,
      naming: namingShutAtFirst,
      menu: menuInAtFirst,
      row: noRowOpen<MenuRow>(),
      here: null,
      credits: null,
      membership: ready.session.hosting ? membershipOfHost : membershipOffered,
    },
    hasJoined(from) && speaks !== null ? [speaking(speaks)] : [],
  );
}

export function endedUnseen(
  from: PlaceOf<"starting_up">,
  notStarted: keyof typeof wasUnseen,
  effects: readonly EffectOnEntering[],
): StepTo<PlaceOf<"session_ended">> {
  const { speaks } = from;
  return goes(from, { kind: "session_ended", speaks, conversation: nothingSaid, was: wasUnseen[notStarted] }, effects);
}

const keysOf = ({ ready }: PlaceOf<"in_session">, key: HostKey): Parameters<typeof wasHosted>[0] => ({
  key,
  guestKey: ready.session.guest_key,
});

export function endedVisiting(
  from: PlaceOf<"in_session">,
  effects: readonly EffectOnEntering[],
): StepTo<PlaceOf<"session_ended">> {
  const { speaks, conversation, ready } = from;
  const was = wasVisited(ready.session.guest_key);
  return goes(from, { kind: "session_ended", speaks, conversation, was }, effects);
}

export function endedHosting(from: PlaceOf<"in_session">, key: HostKey): StepTo<PlaceOf<"session_ended">> {
  const { speaks, conversation } = from;
  return goes(from, { kind: "session_ended", speaks, conversation, was: wasHosted(keysOf(from, key)) }, []);
}

export function endedByHost(
  from: PlaceOf<"in_session">,
  key: HostKey,
  effects: readonly (EffectOnEntering | TellsSession)[],
): StepTo<PlaceOf<"session_ended">> {
  const { speaks, conversation } = from;
  return goes(from, { kind: "session_ended", speaks, conversation, was: wasEndedHere(keysOf(from, key)) }, effects);
}

export function speaking(language: Language): TellsSession {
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

export function hasJoined({ ready, recorder }: PlaceOf<"joining" | "in_session">): boolean {
  return ready.session.hosting || !isUnasked(recorder);
}

export function rowOpen(place: Place): AccountRow | null {
  switch (place.kind) {
    case "start":
      return openIn(place.row);
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return null;
  }
}
