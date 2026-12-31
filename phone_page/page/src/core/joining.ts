import type { OnItsWay, Ready, SessionOver, StartFailed } from "../wire/front_desk_asks";
import type { SessionKey } from "../wire/keys";
import type { LanguageCode, LetIn } from "../wire/session_messages";
import { nothingSaid } from "./conversation";
import { ENDED_LINE, lettingGoOf } from "./ending";
import {
  type AnswerHandlers,
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  SILENT_AFTER_SECONDS,
  STILL_UNREACHED,
  UNREACHED,
} from "./front_desk";
import type { Connection, JoiningHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { invitedBy } from "./invitation";
import { forgetting, type Kept, keeping } from "./kept";
import { CHOOSE_FIRST, chosen, speaking, spokenOn } from "./languages";
import { menuShut } from "./menu";
import { joined, micWanted, whereSoundGoes } from "./mic";
import { hasJoined, type Invited, isHeardOf, keyOf, type Place, type PlaceOf, type StartingUp } from "./place";
import { speechModelsAsked } from "./speech_models";
import { askingToEnd, atStart, cancelling } from "./start";
import { keyToCancel, paceAtFirst, paceTold, startWaitedOn } from "./start_up";
import { assertShowing, connectionAddress, type Handlers, type Step, unchanged } from "./step";

export const joiningHandlers: Handlers<JoiningHappening> = {
  start_tapped: (place, { key, at }, signIn) => {
    assertShowing(place, "start");
    if (signIn.kind !== "signed_in" || signIn.group === null) {
      throw new Error("The person tapped Start session with no Group to start it for");
    }
    const { group } = signIn;
    const speaks = chosen(place.speaks);
    return {
      place: startingUp({
        speaks,
        session: { kind: "start_tap", host_key: key, sound_goes: signIn.sound_goes },
        pace: paceAtFirst(at),
      }),
      effects: [
        keeping({ key, lastStart: { group, speaks, speechModels: signIn.speechModels } }),
        asking({
          kind: "start_session",
          sign_in: signIn.sign_in,
          group: group.id,
          host_key: key,
          speech_models: speechModelsAsked(signIn),
        }),
      ],
    };
  },
  cancel_tapped: (place) => {
    const key = place.kind === "starting_up" || place.kind === "joining" ? keyToCancel(place) : null;
    if (key === null) {
      throw new Error(`The person tapped Cancel while showing ${place.kind}, which isn't a start they host`);
    }
    const cancelled = cancelling(place.speaks, key);
    const letGo = place.kind === "joining" ? lettingGoOf(place) : [];
    return { place: cancelled.place, effects: [...letGo, ...cancelled.effects] };
  },
  still_unanswered: (place) =>
    place.kind === "starting_up" ? { place: { ...place, silent: true }, effects: [] } : unchanged(place),
  join_tapped: (place, { mic }) => {
    if (place.kind === "in_session") {
      return joined({ ...place, invited: null }, mic);
    }
    assertInvited(place);
    return { place: { ...place, speaks: chosen(place.speaks), invited: null }, effects: [] };
  },
  invited_languages_tapped: (place) => {
    assertInvited(place);
    return { place: { ...place, invited: { choosing: !place.invited.choosing } }, effects: [] };
  },
  connection_closed: (place, { connection }) => afterClosed(place, connection),
};

export const joiningAnswers: AnswerHandlers<"start_session" | "follow_start", Place, Step> = {
  start_session: (place, answer, { asked: { host_key } }) => {
    if (place.kind !== "starting_up" || keyOf(place.session) !== host_key) {
      return { place, effects: [askingToEnd(host_key)] };
    }
    const { speaks, pace } = place;
    switch (answer?.kind) {
      case undefined:
        return { place: { ...place, silent: true }, effects: [following(host_key, ASKED_AGAIN_AFTER_SECONDS)] };
      case "hosting":
      case "visiting": {
        const waiting = waitingOn(startingUp({ speaks, session: answer, pace }), 0);
        return { place: waiting.place, effects: [keeping({ key: keyOf(answer) }), ...waiting.effects] };
      }
      case "all_rooms_busy":
        return { place: atStart({ speaks, problem: answer.why }), effects: [forgetting(host_key)] };
      case "not_a_member":
        return { place: atStart({ speaks, problem: NOT_A_MEMBER }), effects: [forgetting(host_key)] };
      case "signed_out":
        return { place: atStart({ speaks, problem: null }), effects: [forgetting(host_key)] };
    }
  },
  follow_start: (place, answer, { asked: { key }, at }) => {
    if (place.kind !== "starting_up" || key !== keyOf(place.session)) {
      return unchanged(place);
    }
    const again = [following(key, ASKED_AGAIN_AFTER_SECONDS)];
    switch (answer?.kind) {
      case undefined:
        return { place, effects: again };
      case "on_its_way":
        return { place: place.lost === null ? startUpTold(place, answer, at) : place, effects: again };
      case "ready":
        return sentIn(place, answer);
      case "start_failed":
      case "session_over":
        return { place: overUnseen(place, answer), effects: [forgetting(key)] };
    }
  },
};

const NOT_A_MEMBER = "You're no longer a Member of that Group. Start with another.";

export function opened(address: string, speaks: LanguageCode | null, key: Kept["key"]): Step {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    return waitingOn(
      startingUp({ speaks, session: { kind: "invite_link", guest_key: guestKey }, invited: { choosing: false } }),
      0,
    );
  }
  return key === null
    ? { place: atStart({ speaks, problem: null }), effects: [] }
    : waitingOn(
        startingUp({
          speaks,
          session: { kind: "kept_key", key },
          invited: speaks === null ? { choosing: false } : null,
        }),
        0,
      );
}

function startingUp(knows: Pick<StartingUp, "speaks" | "session"> & Partial<StartingUp>): StartingUp {
  const nothingElse = { stage: null, pace: null, invited: null, lost: null, silent: false, copying: null };
  return { ...nothingElse, ...knows, kind: "starting_up" };
}

function waitingOn(place: StartingUp, after: number): Step {
  return {
    place,
    effects: [
      following(keyOf(place.session), after),
      { kind: "later", seconds: after + SILENT_AFTER_SECONDS, happening: { kind: "still_unanswered" } },
    ],
  };
}

function following(key: SessionKey, after: number): AskEffect {
  return askingLater({ kind: "follow_start", key }, after);
}

function startUpTold(place: StartingUp, answer: OnItsWay, at: number): StartingUp {
  const { session, stage } = answer;
  return { ...place, session, stage, pace: paceTold(place.pace, answer, at) };
}

function overUnseen(place: StartingUp, answer: StartFailed | SessionOver): Place {
  const { speaks, session, stage, lost } = place;
  if (session.kind === "invite_link" || session.kind === "visiting") {
    return { kind: "session_ended", speaks, was: { kind: "unseen", notStarted: whyNotStarted(answer, stage) } };
  }
  if (answer.kind === "start_failed") {
    return atStart({ speaks, problem: answer.why });
  }
  if (session.kind === "start_tap") {
    return atStart({ speaks, problem: UNREACHED });
  }
  return atStart({ speaks, problem: lost === null ? null : ENDED_LINE });
}

function whyNotStarted(answer: StartFailed | SessionOver, stage: StartingUp["stage"]): "failed" | "ended" | null {
  if (answer.kind === "start_failed") {
    return "failed";
  }
  return !answer.was_live && stage !== null ? "ended" : null;
}

function sentIn(place: StartingUp, { session, address }: Ready): Step {
  const { stage, silent, ...known } = place;
  return {
    place: { ...known, kind: "joining", session, address },
    effects: [
      {
        kind: "connect",
        connection: "text",
        address: connectionAddress("text", address),
        first: { kind: "arrived", key: keyOf(session) },
      },
    ],
  };
}

export function letIn(place: Place, { audio_key }: LetIn): Step {
  assertShowing(place, "joining");
  const { pace, lost, ...known } = place;
  const session: PlaceOf<"in_session"> = {
    ...known,
    kind: "in_session",
    audioKey: audio_key,
    here: 0,
    conversation: nothingSaid,
    menu: menuShut,
    recorder: lost ?? { kind: "waiting" },
    creditsLow: false,
    membership: known.session.kind === "hosting" ? null : { kind: "offered" },
  };
  return { place: session, effects: hasJoined(session) && place.speaks !== null ? [speaking(place.speaks)] : [] };
}

function afterClosed(place: Place, connection: Connection): Step {
  if (place.kind !== "joining" && place.kind !== "in_session") {
    throw new Error(`The page's ${connection} connection closed while showing ${place.kind}`);
  }
  const { speaks, session, invited, copying } = place;
  const recorder = place.kind === "joining" ? (place.lost ?? { kind: "waiting" }) : place.recorder;
  const lost = micWanted(recorder) ? ({ kind: "off_but_wanted", why: "stopped" } as const) : recorder;
  const again = waitingOn(startingUp({ speaks, session, invited, copying, lost }), ASKED_AGAIN_AFTER_SECONDS);
  return { place: again.place, effects: [...lettingGoOf(place), ...again.effects] };
}

export interface InvitedShown {
  readonly group: string;
  readonly speaks: string;
  readonly choosing: boolean;
  readonly line: string;
  readonly ready: boolean;
}

function invitedShown(place: Place): InvitedShown | null {
  if (!("invited" in place) || place.invited === null || !isHeardOf(place.session)) {
    return null;
  }
  const { invited, session } = place;
  return {
    group: session.group_name,
    speaks: spokenOn(place.speaks),
    choosing: invited.choosing,
    line: place.speaks === null ? CHOOSE_FIRST : whereSoundGoes(session),
    ready: place.speaks !== null,
  };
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
  const waits = place.kind === "starting_up" || place.kind === "joining";
  if (!waits || startWaitedOn(place) || invitedShown(place) !== null) {
    return null;
  }
  return { line: place.kind === "starting_up" && place.silent ? STILL_UNREACHED : null };
}

function assertInvited(
  place: Place,
): asserts place is PlaceOf<"starting_up" | "joining" | "in_session"> & { readonly invited: Invited } {
  if (invitedShown(place) === null) {
    throw new Error(`The person tapped You're invited while showing ${place.kind}`);
  }
}
