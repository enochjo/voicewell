import type { MadeName, OnItsWay, PageKey, SessionOver, StartFailed, YourSession } from "../wire/front_desk_asks";
import type { Language, LetIn } from "../wire/session_messages";
import { askingAgain, askingLater, type EffectAtAnyTime, type EffectOnEntering } from "./effect";
import { ASKED_AGAIN_AFTER_SECONDS, asking, hostKeyMade, hostsKey } from "./front_desk";
import { groupIn } from "./group_picked";
import type { JoiningHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { invitedBy } from "./invitation";
import { type InvitedAt, invitedAnswered, invitedLanguagesTapped, isChoosing, isInvited } from "./invited";
import { forgetting, type Kept, keeping } from "./kept";
import { CHOOSE_FIRST, chosen, spokenOn } from "./languages";
import {
  type LastBegun,
  lastFailed,
  lastFoundNoRoom,
  lastOver,
  lastSettled,
  lastUnreached,
  lastWasNoMembers,
} from "./last_session";
import { type Beginning, changes, type StepTo, standing, stays } from "./machine";
import { joined, whereSoundGoes } from "./mic";
import { type Pace, paceTold } from "./pace";
import { fellSilent, silenceAfter, unreachedSays, wasAnswered } from "./patience";
import {
  atStart,
  endedUnseen,
  inSession,
  joiningOf,
  openedAtStart,
  openedByInviteLink,
  openedByKeptKey,
  type Place,
  type PlaceOf,
  startingAgain,
  startingUp,
} from "./place";
import { knownOnItsWay, knownToBeYours, knownUnanswered, sessionTold, stageTold } from "./session_known";
import { askingToEnd, cancelling } from "./start";
import { cancellable, isHosts, startWaitedOn } from "./start_up";
import {
  type Handlers,
  mayComeLate,
  mayComeLateFor,
  onlyHappensAt,
  type PlaceAnswers,
  type UndoneAnswers,
  undoneWhenLate,
} from "./step";

export const joiningHandlers: Handlers<JoiningHappening> = {
  start_tapped: onlyHappensAt({
    start: (place, { key: made, at }, signIn) => {
      const key = hostKeyMade(made);
      const { group: picked, told } = standing(signIn, "signed_in");
      const group = groupIn(picked);
      if (group === null) {
        throw new Error("The person tapped Start session with no Group to start it for");
      }
      const speaks = chosen(place.speaks);
      const start = { kind: "start_session", sign_in: told.sign_in, group: group.id, host_key: key } as const;
      return startingUp(place, { start, speaks, at }, [keeping({ key, lastStart: { group, speaks } })]);
    },
  }),
  cancel_tapped: onlyHappensAt({ starting_up: cancelled, joining: cancelled }),
  still_unanswered: mayComeLate({
    starting_up: (place) => changes(place, { patience: fellSilent(place.patience) }, []),
  }),
  join_tapped: onlyHappensAt({
    starting_up: (place) =>
      changes(place, { speaks: chosen(place.speaks), invited: invitedAnswered(asInvited(place)) }, []),
    joining: (place) =>
      changes(place, { speaks: chosen(place.speaks), invited: invitedAnswered(asInvited(place)) }, []),
    in_session: (place, { mic }) => joined(place, { mic }),
  }),
  invited_languages_tapped: onlyHappensAt({
    starting_up: (place) => changes(place, { invited: invitedLanguagesTapped(asInvited(place)) }, []),
    joining: (place) => changes(place, { invited: invitedLanguagesTapped(asInvited(place)) }, []),
    in_session: (place) => changes(place, { invited: invitedLanguagesTapped(asInvited(place)) }, []),
  }),
  connection_closed: onlyHappensAt({ joining: afterClosed, in_session: afterClosed }),
};

export const joiningAnswers: PlaceAnswers<"follow_start"> & UndoneAnswers = {
  start_session: undoneWhenLate(
    {
      isFor: (place, _, { asked }) => keyAt(place) === asked.host_key,
      elsewhere: (_, __, { asked }) => [askingToEnd(asked.host_key)],
    },
    {
      starting_up: (place, answer, { asked: { host_key } }) => {
        const tapped = standing(place.known, "start_tap");
        switch (answer?.kind) {
          case undefined:
            return changes(
              place,
              {
                known: knownUnanswered(tapped, [followingLater(host_key, ASKED_AGAIN_AFTER_SECONDS)]),
                patience: fellSilent(place.patience),
              },
              [],
            );
          case "your_session": {
            const key = answer.hosting ? host_key : answer.guest_key;
            return changes(
              place,
              {
                key,
                known: knownToBeYours(tapped, answer, waitingFor(key)),
                patience: wasAnswered(place.patience),
              },
              [keeping({ key })],
            );
          }
          case "all_rooms_busy":
            return backAtStart(place, lastFoundNoRoom);
          case "not_a_member":
            return backAtStart(place, lastWasNoMembers);
          case "signed_out":
            return backAtStart(place, lastSettled);
        }
      },
    },
  ),
  follow_start: mayComeLateFor((place, _, { asked }) => keyAt(place) === asked.key, {
    starting_up: (place, answer, to) => {
      const again = [askingAgain(to, ASKED_AGAIN_AFTER_SECONDS)];
      switch (answer?.kind) {
        case undefined:
          return stays(place, again);
        case "on_its_way":
          return startUpTold(place, { answer, at: to.at }, again);
        case "ready":
          return joiningOf(place, answer);
        case "start_failed":
        case "session_over":
          return overUnseen(place, answer);
      }
    },
  }),
};

function keyAt(place: Place): PageKey | null {
  switch (place.kind) {
    case "starting_up":
    case "joining":
    case "in_session":
      return place.key;
    case "start":
    case "session_ended":
      return null;
  }
}

const backAtStart = (place: PlaceOf<"starting_up">, last: LastBegun) => atStart(place, last, [forgetting(place.key)]);

interface OpenedWith extends Pick<Kept, "key"> {
  readonly address: URL;
  readonly speaks: Language | null;
}

export function openedAt({ address, speaks, key }: OpenedWith): Beginning<Place> {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    return openedByInviteLink({ speaks, key: guestKey }, waitingFor(guestKey));
  }
  return key === null ? openedAtStart(speaks) : openedByKeptKey({ speaks, key }, waitingFor(key));
}

function cancelled(place: PlaceOf<"starting_up" | "joining">): StepTo<PlaceOf<"start">> {
  if (!cancellable(place)) {
    throw new Error("The person tapped Cancel on a start they don't host");
  }
  return cancelling(place, hostsKey({ key: place.key, hosting: isHosts(place) }));
}

const following = (key: PageKey) => ({ kind: "follow_start", key }) as const;

const followingLater = (key: PageKey, seconds: number): EffectOnEntering => askingLater(following(key), seconds);

const waitingFor = (key: PageKey): readonly EffectOnEntering[] => [
  asking(following(key)),
  silenceAfter(0, { kind: "still_unanswered" }),
];

interface ToldOnItsWay {
  readonly answer: OnItsWay;
  readonly at: number;
}

function startUpTold(
  place: PlaceOf<"starting_up">,
  { answer, at }: ToldOnItsWay,
  again: readonly EffectAtAnyTime[],
): StepTo<PlaceOf<"starting_up">> {
  const { pace, known } = place;
  switch (pace.kind) {
    case "reconnecting":
      return stays(place, again);
    case "untold":
    case "on_pace":
      return changes(place, { known: knownOnItsWay(known, answer), pace: paceTold(pace, answer, at) }, again);
  }
}

function overUnseen(
  place: PlaceOf<"starting_up">,
  answer: StartFailed | SessionOver,
): StepTo<PlaceOf<"start" | "session_ended">> {
  switch (place.known.kind) {
    case "invite_link":
      return guestsUnseen(place, answer);
    case "start_tap":
    case "start_unanswered":
      return backAtStart(place, answer.kind === "start_failed" ? lastFailed(answer) : lastUnreached);
    case "kept_key":
      return backAtStart(place, lastWas(place.pace, answer));
    case "yours":
    case "on_its_way":
      return isHosts(place) ? backAtStart(place, lastWas(place.pace, answer)) : guestsUnseen(place, answer);
  }
}

function lastWas({ kind }: Pace, answer: StartFailed | SessionOver): LastBegun {
  if (answer.kind === "start_failed") {
    return lastFailed(answer);
  }
  switch (kind) {
    case "reconnecting":
      return lastOver;
    case "untold":
    case "on_pace":
      return lastSettled;
  }
}

const guestsUnseen = (place: PlaceOf<"starting_up">, answer: StartFailed | SessionOver) =>
  endedUnseen(place, whyNotStarted(place, answer), [forgetting(place.key)]);

function whyNotStarted({ known }: PlaceOf<"starting_up">, answer: StartFailed | SessionOver) {
  if (answer.kind === "start_failed") {
    return "failed_unseen";
  }
  return !answer.was_live && stageTold(known) !== null ? "ended_unseen" : "unseen";
}

export const joiningTold: Handlers<LetIn> = {
  let_in: onlyHappensAt({ joining: (place, { audio_key }) => inSession(place, audio_key) }),
};

function afterClosed(place: PlaceOf<"joining" | "in_session">): StepTo<PlaceOf<"starting_up">> {
  return startingAgain(place, [
    followingLater(place.key, ASKED_AGAIN_AFTER_SECONDS),
    silenceAfter(ASKED_AGAIN_AFTER_SECONDS, { kind: "still_unanswered" }),
  ]);
}

export const JOINS_SHOWN = { withMic: "Join session", withoutMic: "Join without mic" } as const;

export interface InvitedShown {
  readonly group: MadeName;
  readonly speaks: string;
  readonly choosing: boolean;
  readonly line: string;
  readonly ready: boolean;
}

type Invitable = PlaceOf<"starting_up" | "joining" | "in_session">;

function invitedShown(place: Place): InvitedShown | null {
  switch (place.kind) {
    case "starting_up":
    case "joining":
    case "in_session":
      return invitedAt(place);
    case "start":
    case "session_ended":
      return null;
  }
}

function sessionOf(place: Invitable): YourSession | null {
  switch (place.kind) {
    case "starting_up":
      return sessionTold(place.known);
    case "joining":
    case "in_session":
      return place.ready.session;
  }
}

function invitedAt(place: Invitable): InvitedShown | null {
  const { invited, speaks } = place;
  const session = sessionOf(place);
  if (!isInvited(invited) || session === null) {
    return null;
  }
  return {
    group: session.group_name,
    speaks: spokenOn(speaks),
    choosing: isChoosing(invited),
    line: speaks === null ? CHOOSE_FIRST : whereSoundGoes(session.hosting),
    ready: speaks !== null,
  };
}

function asInvited(place: Invitable): InvitedAt<"asked" | "choosing_language"> {
  if (invitedAt(place) === null) {
    throw new Error("The person tapped You're invited without being shown it");
  }
  return standing(place.invited, "asked", "choosing_language");
}

type PageShown =
  | { readonly kind: "unanswered"; readonly line: string | null }
  | { readonly kind: "invited"; readonly invited: InvitedShown }
  | { readonly kind: "start" }
  | { readonly kind: "session" };

export function pageShown(page: PageHeld): PageShown {
  const { place } = pageIn(page);
  const unanswered = unansweredShown(place);
  if (unanswered !== null) {
    return { kind: "unanswered", ...unanswered };
  }
  const invited = invitedShown(place);
  if (invited !== null) {
    return { kind: "invited", invited };
  }
  switch (place.kind) {
    case "start":
      return { kind: "start" };
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return { kind: "session" };
  }
}

function unansweredShown(place: Place): { readonly line: string | null } | null {
  switch (place.kind) {
    case "starting_up":
      return isShownWaiting(place) ? null : { line: unreachedSays(place.patience) };
    case "joining":
      return isShownWaiting(place) ? null : { line: null };
    case "start":
    case "in_session":
    case "session_ended":
      return null;
  }
}

const isShownWaiting = (place: Invitable) => startWaitedOn(place) || invitedAt(place) !== null;
