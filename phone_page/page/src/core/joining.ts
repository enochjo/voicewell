import type { OnItsWay, PageKey, SessionOver, StartFailed, StartStage } from "../wire/front_desk_asks";
import type { Language, LetIn } from "../wire/session_messages";
import type { Effect } from "./effect";
import { ENDED_LINE } from "./ending";
import {
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  hostKeyMade,
  hostsKey,
  SILENT_AFTER_SECONDS,
  STILL_UNREACHED,
  UNREACHED,
} from "./front_desk";
import type { JoiningHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { invitedBy } from "./invitation";
import { type Invited, invitedLanguagesTapped, isChoosing } from "./invited";
import { forgetting, type Kept, keeping } from "./kept";
import { CHOOSE_FIRST, chosen, spokenOn } from "./languages";
import { type Beginning, changes, type StepTo, standing, stays } from "./machine";
import { joined, whereSoundGoes } from "./mic";
import type { SessionWasAt } from "./over";
import {
  atStart,
  endedUnseen,
  inSession,
  joiningOf,
  openedAtStart,
  openedStartingUp,
  type Place,
  type PlaceOf,
  sessionTold,
  startingAgain,
  startingUp,
} from "./place";
import { askingToEnd, cancelling } from "./start";
import { cancellable, isHosts, paceAtFirst, paceTold, startWaitedOn } from "./start_up";
import { type Handlers, mayComeLate, mayComeLateAndStill, onlyHappensAt, type PlaceAnswers } from "./step";

export const joiningHandlers: Handlers<JoiningHappening> = {
  start_tapped: onlyHappensAt({
    start: (place, { key: made, at }, signIn) => {
      const key = hostKeyMade(made);
      const { group, sign_in } = standing(signIn, "signed_in");
      if (group === null) {
        throw new Error("The person tapped Start session with no Group to start it for");
      }
      const speaks = chosen(place.speaks);
      return startingUp(place, { speaks, key, session: "start_tap", pace: paceAtFirst(at) }, [
        keeping({ key, lastStart: { group, speaks } }),
        asking({ kind: "start_session", sign_in, group: group.id, host_key: key }),
      ]);
    },
  }),
  cancel_tapped: onlyHappensAt({ starting_up: cancelled, joining: cancelled }),
  still_unanswered: mayComeLate({ starting_up: (place) => changes(place, { silent: true }, []) }),
  join_tapped: onlyHappensAt({
    starting_up: (place) => {
      assertInvited(place);
      return changes(place, { speaks: chosen(place.speaks), invited: null }, []);
    },
    joining: (place) => {
      assertInvited(place);
      return changes(place, { speaks: chosen(place.speaks), invited: null }, []);
    },
    in_session: (place, { mic }) => joined(place, { mic }),
  }),
  invited_languages_tapped: onlyHappensAt({
    starting_up: (place) => changes(place, { invited: choosingOrNot(place) }, []),
    joining: (place) => changes(place, { invited: choosingOrNot(place) }, []),
    in_session: (place) => changes(place, { invited: choosingOrNot(place) }, []),
  }),
  connection_closed: onlyHappensAt({ joining: afterClosed, in_session: afterClosed }),
};

export const joiningAnswers: PlaceAnswers<"start_session" | "follow_start"> = {
  start_session: mayComeLateAndStill((_, __, { asked }) => [askingToEnd(asked.host_key)], {
    starting_up: (place, answer, { asked: { host_key } }) => {
      if (place.key !== host_key) {
        return stays(place, [askingToEnd(host_key)]);
      }
      switch (answer?.kind) {
        case undefined:
          return changes(place, { silent: true }, [following(host_key, ASKED_AGAIN_AFTER_SECONDS)]);
        case "your_session": {
          const key = answer.hosting ? host_key : answer.guest_key;
          return changes(place, { key, session: answer, silent: false }, [keeping({ key }), ...waitingFor(key, 0)]);
        }
        case "all_rooms_busy":
          return backAtStart(place, ALL_ROOMS_BUSY);
        case "not_a_member":
          return backAtStart(place, NOT_A_MEMBER);
        case "signed_out":
          return backAtStart(place, null);
      }
    },
  }),
  follow_start: mayComeLate({
    starting_up: (place, answer, { asked: { key }, at }) => {
      if (key !== place.key) {
        return stays(place, []);
      }
      const again = [following(key, ASKED_AGAIN_AFTER_SECONDS)];
      switch (answer?.kind) {
        case undefined:
          return stays(place, again);
        case "on_its_way":
          return startUpTold(place, { ...answer, at }, again);
        case "ready":
          return joiningOf(place, answer);
        case "start_failed":
        case "session_over":
          return overUnseen(place, answer);
      }
    },
  }),
};

const backAtStart = (place: PlaceOf<"starting_up">, problem: string | null) =>
  atStart(place, { problem, cancelling: null }, [forgetting(place.key)]);

const ALL_ROOMS_BUSY = "Every computer is busy. Try again in a few minutes.";

const NOT_A_MEMBER = "You're no longer a Member of that Group. Start with another.";

interface OpenedWith extends Pick<Kept, "key"> {
  readonly address: URL;
  readonly speaks: Language | null;
}

export function opened({ address, speaks, key }: OpenedWith): Beginning<Place> {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    return openedStartingUp({ speaks, key: guestKey, session: "invite_link" }, waitingFor(guestKey, 0));
  }
  return key === null
    ? openedAtStart(speaks)
    : openedStartingUp({ speaks, key, session: "kept_key" }, waitingFor(key, 0));
}

function cancelled(place: PlaceOf<"starting_up" | "joining">): StepTo<PlaceOf<"start">> {
  if (!cancellable(place)) {
    throw new Error("The person tapped Cancel on a start they don't host");
  }
  return cancelling(place, hostsKey({ key: place.key, hosting: isHosts(place.session) }));
}

const waitingFor = (key: PageKey, after: number): readonly Effect[] => [
  following(key, after),
  { kind: "later", seconds: after + SILENT_AFTER_SECONDS, happening: { kind: "still_unanswered" } },
];

function following(key: PageKey, after: number): AskEffect {
  return askingLater({ kind: "follow_start", key }, after);
}

interface OnItsWayAt extends OnItsWay {
  readonly at: number;
}

function startUpTold(
  place: PlaceOf<"starting_up">,
  { session, stage, at, ...pace }: OnItsWayAt,
  again: readonly Effect[],
): StepTo<PlaceOf<"starting_up">> {
  return place.pace === "reconnecting"
    ? stays(place, again)
    : changes(place, { session, stage, pace: paceTold(place.pace, pace, at) }, again);
}

function overUnseen(
  place: PlaceOf<"starting_up">,
  answer: StartFailed | SessionOver,
): StepTo<PlaceOf<"start" | "session_ended">> {
  switch (place.session) {
    case "invite_link":
      return guestsUnseen(place, answer);
    case "start_tap":
      return backAtStart(place, answer.kind === "start_failed" ? answer.why : UNREACHED);
    case "kept_key":
      return backAtStart(place, whyOver(place, answer));
  }
  return place.session.hosting ? backAtStart(place, whyOver(place, answer)) : guestsUnseen(place, answer);
}

function whyOver({ pace }: PlaceOf<"starting_up">, answer: StartFailed | SessionOver): string | null {
  if (answer.kind === "start_failed") {
    return answer.why;
  }
  return pace === "reconnecting" ? ENDED_LINE : null;
}

const guestsUnseen = (place: PlaceOf<"starting_up">, answer: StartFailed | SessionOver) =>
  endedUnseen(place, whyNotStarted(answer, place.stage), [forgetting(place.key)]);

function whyNotStarted(
  answer: StartFailed | SessionOver,
  stage: StartStage | null,
): SessionWasAt<"unseen">["notStarted"] {
  if (answer.kind === "start_failed") {
    return "failed";
  }
  return !answer.was_live && stage !== null ? "ended" : null;
}

export const joiningTold: Handlers<LetIn> = {
  let_in: onlyHappensAt({ joining: (place, { audio_key }) => inSession(place, audio_key) }),
};

function afterClosed(place: PlaceOf<"joining" | "in_session">): StepTo<PlaceOf<"starting_up">> {
  return startingAgain(place, waitingFor(place.key, ASKED_AGAIN_AFTER_SECONDS));
}

export const JOINS_SHOWN = { withMic: "Join session", withoutMic: "Join without mic" } as const;

export interface InvitedShown {
  readonly group: string;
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

function invitedAt({ invited, session: known, speaks }: Invitable): InvitedShown | null {
  const session = sessionTold(known);
  if (invited === null || session === null) {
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

const choosingOrNot = (place: Invitable) => invitedLanguagesTapped(assertInvited(place));

function assertInvited(place: Invitable): Invited {
  if (place.invited === null || invitedAt(place) === null) {
    throw new Error("The person tapped You're invited without being shown it");
  }
  return place.invited;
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
      return isShownWaiting(place) ? null : { line: place.silent ? STILL_UNREACHED : null };
    case "joining":
      return isShownWaiting(place) ? null : { line: null };
    case "start":
    case "in_session":
    case "session_ended":
      return null;
  }
}

const isShownWaiting = (place: Invitable) => startWaitedOn(place) || invitedAt(place) !== null;
