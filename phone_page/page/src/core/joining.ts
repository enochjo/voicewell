import type { OnItsWay, Ready, SessionOver, StartFailed, StartStage } from "../wire/front_desk_asks";
import type { LetIn } from "../wire/session_messages";
import { nothingSaid } from "./conversation";
import { ENDED_LINE, lettingGoOf } from "./ending";
import {
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  hostKeyIn,
  SILENT_AFTER_SECONDS,
  STILL_UNREACHED,
  UNREACHED,
} from "./front_desk";
import type { JoiningHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { invitedBy } from "./invitation";
import { forgetting, type Kept, keeping } from "./kept";
import { CHOOSE_FIRST, chosen, speaking, spokenOn } from "./languages";
import { standing } from "./machine";
import { membershipAtFirst } from "./membership";
import { menuShut } from "./menu";
import { joined, recorderOnArrival, recorderOnceLost, whereSoundGoes } from "./mic";
import {
  atStart,
  endedAs,
  hasJoined,
  type Invited,
  inSession,
  joiningOf,
  openedAtStart,
  openedStartingUp,
  type Place,
  type PlaceOf,
  startingUp,
} from "./place";
import { askingToEnd, cancelling } from "./start";
import { cancellable, paceAtFirst, paceTold, startWaitedOn } from "./start_up";
import {
  connectionAddress,
  type Handlers,
  mayComeLate,
  mayComeLateAndStill,
  onlyHappensAt,
  type PlaceAnswers,
  type StepTo,
} from "./step";

export const joiningHandlers: Handlers<JoiningHappening> = {
  start_tapped: onlyHappensAt({
    start: (place, { key, at }, signIn) => {
      const { group, sign_in } = standing(signIn, "signed_in");
      if (group === null) {
        throw new Error("The person tapped Start session with no Group to start it for");
      }
      const speaks = chosen(place.speaks);
      return {
        to: startingUp(place, { speaks, key, session: "start_tap", pace: paceAtFirst(at) }),
        effects: [
          keeping({ key, lastStart: { group, speaks } }),
          asking({ kind: "start_session", sign_in, group: group.id, host_key: hostKeyIn(key) }),
        ],
      };
    },
  }),
  cancel_tapped: onlyHappensAt({
    starting_up: (place) => cancelled(place),
    joining: (place) => {
      const { to, effects } = cancelled(place);
      return { to, effects: [...lettingGoOf(place), ...effects] };
    },
  }),
  still_unanswered: mayComeLate({ starting_up: (place) => ({ to: { ...place, silent: true }, effects: [] }) }),
  join_tapped: onlyHappensAt({
    starting_up: (place) => {
      assertInvited(place);
      return { to: { ...place, speaks: chosen(place.speaks), invited: null }, effects: [] };
    },
    joining: (place) => {
      assertInvited(place);
      return { to: { ...place, speaks: chosen(place.speaks), invited: null }, effects: [] };
    },
    in_session: (place, { mic }) => joined({ ...place, invited: null }, { mic }),
  }),
  invited_languages_tapped: onlyHappensAt({
    starting_up: (place) => ({ to: { ...place, invited: choosingOrNot(place) }, effects: [] }),
    joining: (place) => ({ to: { ...place, invited: choosingOrNot(place) }, effects: [] }),
    in_session: (place) => ({ to: { ...place, invited: choosingOrNot(place) }, effects: [] }),
  }),
  connection_closed: onlyHappensAt({ joining: afterClosed, in_session: afterClosed }),
};

export const joiningAnswers: PlaceAnswers<"start_session" | "follow_start"> = {
  start_session: mayComeLateAndStill((_, __, { asked }) => [askingToEnd(asked.host_key)], {
    starting_up: (place, answer, { asked: { host_key } }) => {
      if (place.key !== host_key) {
        return { to: place, effects: [askingToEnd(host_key)] };
      }
      const { speaks, pace } = place;
      switch (answer?.kind) {
        case undefined:
          return { to: { ...place, silent: true }, effects: [following(host_key, ASKED_AGAIN_AFTER_SECONDS)] };
        case "your_session": {
          const key = answer.hosting ? host_key : answer.guest_key;
          const { to, effects } = waitingOn(startingUp(place, { speaks, key, session: answer, pace }), 0);
          return { to, effects: [keeping({ key }), ...effects] };
        }
        case "all_rooms_busy":
          return { to: atStart(place, ALL_ROOMS_BUSY), effects: [forgetting(host_key)] };
        case "not_a_member":
          return { to: atStart(place, NOT_A_MEMBER), effects: [forgetting(host_key)] };
        case "signed_out":
          return { to: atStart(place, null), effects: [forgetting(host_key)] };
      }
    },
  }),
  follow_start: mayComeLate({
    starting_up: (place, answer, { asked: { key }, at }) => {
      if (key !== place.key) {
        return { to: place, effects: [] };
      }
      const again = [following(key, ASKED_AGAIN_AFTER_SECONDS)];
      switch (answer?.kind) {
        case undefined:
          return { to: place, effects: again };
        case "on_its_way":
          return { to: place.lost === null ? startUpTold(place, answer, at) : place, effects: again };
        case "ready":
          return sentIn(place, answer);
        case "start_failed":
        case "session_over":
          return { to: overUnseen(place, answer), effects: [forgetting(key)] };
      }
    },
  }),
};

const ALL_ROOMS_BUSY = "Every computer is busy. Try again in a few minutes.";

const NOT_A_MEMBER = "You're no longer a Member of that Group. Start with another.";

export function opened(
  address: string,
  speaks: string | null,
  key: Kept["key"],
): StepTo<PlaceOf<"start" | "starting_up">> {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    const invited = { choosing: false };
    return waitingOn(openedStartingUp({ speaks, key: guestKey, session: "invite_link", invited }), 0);
  }
  return key === null
    ? { to: openedAtStart(speaks), effects: [] }
    : waitingOn(openedStartingUp({ speaks, key, session: "kept_key" }), 0);
}

function cancelled(place: PlaceOf<"starting_up" | "joining">): StepTo<PlaceOf<"start">> {
  if (!cancellable(place)) {
    throw new Error("The person tapped Cancel on a start they don't host");
  }
  return cancelling(place, hostKeyIn(place.key));
}

function waitingOn(place: PlaceOf<"starting_up">, after: number): StepTo<PlaceOf<"starting_up">> {
  return {
    to: place,
    effects: [
      following(place.key, after),
      { kind: "later", seconds: after + SILENT_AFTER_SECONDS, happening: { kind: "still_unanswered" } },
    ],
  };
}

function following(key: string, after: number): AskEffect {
  return askingLater({ kind: "follow_start", key }, after);
}

function startUpTold(
  place: PlaceOf<"starting_up">,
  { session, stage, ...pace }: OnItsWay,
  at: number,
): PlaceOf<"starting_up"> {
  return { ...place, session, stage, pace: paceTold(place.pace, pace, at) };
}

function overUnseen(
  place: PlaceOf<"starting_up">,
  answer: StartFailed | SessionOver,
): PlaceOf<"start" | "session_ended"> {
  switch (place.session) {
    case "invite_link":
      return guestsUnseen(place, answer);
    case "start_tap":
      return atStart(place, answer.kind === "start_failed" ? answer.why : UNREACHED);
    case "kept_key":
      return atStart(place, whyOver(place, answer));
  }
  return place.session.hosting ? atStart(place, whyOver(place, answer)) : guestsUnseen(place, answer);
}

function whyOver({ lost }: PlaceOf<"starting_up">, answer: StartFailed | SessionOver): string | null {
  if (answer.kind === "start_failed") {
    return answer.why;
  }
  return lost === null ? null : ENDED_LINE;
}

const guestsUnseen = (place: PlaceOf<"starting_up">, answer: StartFailed | SessionOver) =>
  endedAs(place, { kind: "unseen", notStarted: whyNotStarted(answer, place.stage) });

function whyNotStarted(answer: StartFailed | SessionOver, stage: StartStage | null): "failed" | "ended" | null {
  if (answer.kind === "start_failed") {
    return "failed";
  }
  return !answer.was_live && stage !== null ? "ended" : null;
}

function sentIn(place: PlaceOf<"starting_up">, ready: Ready): StepTo<PlaceOf<"joining">> {
  return {
    to: joiningOf(place, ready),
    effects: [
      {
        kind: "connect",
        connection: "text",
        address: connectionAddress("text", ready.address),
        first: { kind: "arrived", key: place.key },
      },
    ],
  };
}

export const joiningTold: Handlers<LetIn> = {
  let_in: onlyHappensAt({
    joining: (place, { audio_key }) => {
      const session = inSession(place, {
        audioKey: audio_key,
        conversation: nothingSaid,
        menu: menuShut,
        recorder: recorderOnArrival(place),
        membership: membershipAtFirst(place.session.hosting),
      });
      return { to: session, effects: hasJoined(session) && place.speaks !== null ? [speaking(place.speaks)] : [] };
    },
  }),
};

function afterClosed(place: PlaceOf<"joining" | "in_session">): StepTo<PlaceOf<"starting_up">> {
  const { speaks, key, session, invited, copying } = place;
  const lost = recorderOnceLost(place);
  const again = startingUp(place, { speaks, key, session, invited, copying, lost });
  const { to, effects } = waitingOn(again, ASKED_AGAIN_AFTER_SECONDS);
  return { to, effects: [...lettingGoOf(place), ...effects] };
}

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

function invitedAt({ invited, session, speaks }: Invitable): InvitedShown | null {
  if (invited === null || typeof session === "string") {
    return null;
  }
  return {
    group: session.group_name,
    speaks: spokenOn(speaks),
    choosing: invited.choosing,
    line: speaks === null ? CHOOSE_FIRST : whereSoundGoes(session.hosting),
    ready: speaks !== null,
  };
}

function choosingOrNot(place: Invitable): Invited {
  assertInvited(place);
  return { choosing: place.invited?.choosing !== true };
}

function assertInvited(place: Invitable): void {
  if (invitedAt(place) === null) {
    throw new Error("The person tapped You're invited without being shown it");
  }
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
  return { kind: place.kind === "start" ? "start" : "session" };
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
