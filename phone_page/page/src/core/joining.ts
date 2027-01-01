import type { OnItsWay, Ready, SessionOver, StartFailed } from "../wire/front_desk_asks";
import type { SessionKey } from "../wire/keys";
import type { LanguageCode, LetIn } from "../wire/session_messages";
import type { AnswerHandlers } from "./answers_wanted";
import { nothingSaid } from "./conversation";
import { lettingGoOf } from "./ending";
import {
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
import { joined, micWanted } from "./mic";
import { hasJoined, type Invited, isHeardOf, keyOf, type Place, type PlaceOf, type StartingUp } from "./place";
import { speechModelsAsked } from "./speech_models";
import { atStart, cancelling } from "./start";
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
        session: { kind: "start_tap", host_key: key },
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
  still_unanswered: (place, { begunFor }) =>
    place.kind === "starting_up" && keyOf(place.session) === begunFor
      ? { place: { ...place, silent: true }, effects: [] }
      : unchanged(place),
  join_tapped: (place) => {
    if (place.kind === "in_session") {
      return joined({ ...place, invited: null });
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
    assertShowing(place, "starting_up");
    const { speaks, pace } = place;
    switch (answer?.kind) {
      case undefined:
        return { place: { ...place, silent: true }, effects: [following(host_key, ASKED_AGAIN_AFTER_SECONDS)] };
      case "hosting":
      case "visiting": {
        const key = keyOf(answer);
        return {
          place: startingUp({ speaks, session: answer, pace }),
          effects: [keeping({ key }), following(key, 0)],
        };
      }
      case "all_rooms_busy":
        return {
          place: atStart({ speaks, problem: { kind: "start_failed", why: answer.why } }),
          effects: [forgetting(host_key)],
        };
      case "not_a_member":
        return { place: atStart({ speaks, problem: { kind: "not_a_member" } }), effects: [forgetting(host_key)] };
      case "signed_out":
        return { place: atStart({ speaks, problem: null }), effects: [forgetting(host_key)] };
    }
  },
  follow_start: (place, answer, { asked: { key }, at }) => {
    assertShowing(place, "starting_up");
    switch (answer.kind) {
      case "on_its_way":
        return {
          place: place.lost === null ? startUpTold(place, answer, at) : place,
          effects: [following(key, ASKED_AGAIN_AFTER_SECONDS)],
        };
      case "ready":
        return sentIn(place, answer);
      case "start_failed":
      case "session_over":
        return { place: overUnseen(place, answer), effects: [forgetting(key)] };
    }
  },
};

export function opened(address: string, speaks: LanguageCode | null, key: Kept["key"]): Step {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    return findingAgain(
      startingUp({ speaks, session: { kind: "invite_link", guest_key: guestKey }, invited: { choosing: false } }),
    );
  }
  return key === null
    ? { place: atStart({ speaks, problem: null }), effects: [] }
    : findingAgain(
        startingUp({
          speaks,
          session: { kind: "kept_key", key },
          invited: speaks === null ? { choosing: false } : null,
        }),
      );
}

function startingUp(knows: Pick<StartingUp, "speaks" | "session"> & Partial<StartingUp>): StartingUp {
  const nothingElse = { pace: null, invited: null, lost: null, silent: false, copying: null };
  return { ...nothingElse, ...knows, kind: "starting_up" };
}

function findingAgain(place: StartingUp): Step {
  const key = keyOf(place.session);
  return {
    place,
    effects: [
      following(key, 0),
      { kind: "later", seconds: SILENT_AFTER_SECONDS, happening: { kind: "still_unanswered", begunFor: key } },
    ],
  };
}

function following(key: SessionKey, after: number): AskEffect {
  return askingLater({ kind: "follow_start", key }, after);
}

function startUpTold(place: StartingUp, answer: OnItsWay, at: number): StartingUp {
  return { ...place, session: answer.session, pace: paceTold(place.pace, answer, at) };
}

function overUnseen(place: StartingUp, answer: StartFailed | SessionOver): Place {
  const { speaks, session, lost } = place;
  if (session.kind === "invite_link" || session.kind === "visiting") {
    return { kind: "session_ended", speaks, was: { kind: "unseen", notStarted: whyNotStarted(answer, place) } };
  }
  if (answer.kind === "start_failed") {
    return atStart({ speaks, problem: { kind: "start_failed", why: answer.why } });
  }
  if (session.kind === "start_tap") {
    return atStart({ speaks, problem: { kind: "start_failed", why: UNREACHED } });
  }
  return atStart({ speaks, problem: lost === null ? null : { kind: "session_ended" } });
}

function whyNotStarted(answer: StartFailed | SessionOver, { session, lost }: StartingUp): "failed" | "ended" | null {
  if (answer.kind === "start_failed") {
    return "failed";
  }
  return !answer.was_live && lost === null && isHeardOf(session) ? "ended" : null;
}

function sentIn(place: StartingUp, { session, address }: Ready): Step {
  const { silent, ...known } = place;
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
  const lost = micWanted(recorder) ? ({ kind: "off" } as const) : recorder;
  return {
    place: startingUp({ speaks, session, invited, copying, lost }),
    effects: [...lettingGoOf(place), following(keyOf(session), ASKED_AGAIN_AFTER_SECONDS)],
  };
}

export interface InvitedShown {
  readonly group: string;
  readonly speaks: string;
  readonly choosing: boolean;
  readonly line: string | null;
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
    line: place.speaks === null ? CHOOSE_FIRST : null,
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
