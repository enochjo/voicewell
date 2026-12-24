// Getting a Phone into its session: starting it or opening on it, waiting to be sent in and joining; and all again once its
// connection drops.
import type { OnItsWay, Ready, SessionOver, StartFailed, StartStage, YourSession } from "../world/front_desk_asks";
import type { LetIn } from "../world/session_messages";
import { nothingSaid } from "./conversation";
import { endedLine, lettingGoOf } from "./ending";
import {
  ANSWERED_WITHIN,
  type AnswerHandlers,
  ASKED_AGAIN_AFTER,
  type AskEffect,
  asking,
  SILENT_AFTER,
  stillUnreached,
  unreached,
} from "./front_desk";
import { invitedBy } from "./invitation";
import { forgetting, type Kept, keeping } from "./kept";
import { chooseFirst, chosen, speaking, spokenOn } from "./languages";
import { menuShut } from "./menu";
import { joinedRecording, micWanted, type RecorderPart } from "./mic";
import { hasJoined, type OfSession, type Place, type PlaceOf } from "./place";
import { askingToEnd, atStart, cancelling } from "./start";
import { cancellable, paceAtFirst, paceTold, type StartUpPace, startWaitedOn } from "./start_up";
import { assertShowing, type Connection, connectionAddress, type Handlers, type Step, unchanged } from "./step";

/** You're invited: whether its languages are open to choose from. */
export interface Invited {
  readonly choosing: boolean;
}

// What a page keeps besides, while it isn't in its session.
interface OnTheWay {
  // Null when there was no start to wait for.
  readonly pace: StartUpPace | null;
  // Once its connection has dropped, the recorder it comes back with.
  readonly lost: RecorderPart | null;
}

/** The page asks the Front desk how the start is going, until the session is ready. */
export interface StartingUp extends OnTheWay, Omit<OfSession, "session"> {
  readonly kind: "starting_up";
  // Until the Front desk has told of the session, all the page knows is what it opened its key by.
  readonly session: YourSession | "start_tap" | "invite_link" | "kept_key";
  // How far the start has got, null until the Front desk says.
  readonly stage: StartStage | null;
  // Whether the Front desk has been silent long enough to say it can't be reached.
  readonly silent: boolean;
}

/** The page waits for the session, at its Session address `address`, to let it in. */
export interface Joining extends OnTheWay, OfSession {
  readonly kind: "joining";
  readonly address: string;
}

/** Something that happened to a page on its way into a session, or back into it. */
export type JoiningHappening =
  // The person tapped Start session, once it was ready, when the page's own clock read `at`. The World made `key`, the
  // Host key, for this start alone.
  | { readonly kind: "start_tapped"; readonly key: string; readonly at: number }
  // The Host tapped Cancel while the session starts.
  | { readonly kind: "cancel_tapped" }
  // The time has come to say so if the Front desk has yet to answer how the start is going.
  | { readonly kind: "still_unanswered" }
  // A Guest tapped Join session on You're invited: into a session that is ready, or to wait for one still starting.
  | { readonly kind: "join_tapped" }
  // A Guest tapped the language on You're invited, which opens the languages, or shuts them if open.
  | { readonly kind: "invited_languages_tapped" }
  // The page's connection closed, for whatever reason.
  | { readonly kind: "connection_closed"; readonly connection: Connection };

/** What the page does on each. */
export const joiningHandlers: Handlers<JoiningHappening> = {
  start_tapped: (place, { key, at }, signIn) => {
    assertShowing(place, "start");
    if (signIn.kind !== "signed_in" || signIn.group === null) {
      throw new Error("The person tapped Start session with no Group to start it for");
    }
    const { group } = signIn;
    const speaks = chosen(place.speaks);
    return {
      // How it is going is asked only once it is answered.
      place: startingUp({ speaks, key, session: "start_tap", pace: paceAtFirst(at) }).place,
      effects: [
        // Before it asks, so a page opened again before it is answered gets back to this start.
        keeping({ key, lastStart: { group, speaks } }),
        asking({ kind: "start_session", sign_in: signIn.sign_in, group: group.id, host_key: key }),
      ],
    };
  },
  // The Front desk stops the start, and its billing.
  cancel_tapped: (place) => {
    if ((place.kind !== "starting_up" && place.kind !== "joining") || !cancellable(place)) {
      throw new Error(`The person tapped Cancel while showing ${place.kind}, which isn't a start they host`);
    }
    const cancelled = cancelling(place.speaks, place.key);
    const letGo = place.kind === "joining" ? lettingGoOf(place) : [];
    return { place: cancelled.place, effects: [...letGo, ...cancelled.effects] };
  },
  still_unanswered: (place) =>
    place.kind === "starting_up" ? { place: { ...place, silent: true }, effects: [] } : unchanged(place),
  join_tapped: (place) => {
    assertInvited(place);
    const joined = { ...place, speaks: chosen(place.speaks), invited: null };
    return joined.kind === "in_session" ? joinedRecording(joined) : { place: joined, effects: [] };
  },
  invited_languages_tapped: (place) => {
    assertInvited(place);
    return { place: { ...place, invited: { choosing: !place.invited.choosing } }, effects: [] };
  },
  connection_closed: (place, { connection }) => afterClosed(place, connection),
};

/** What the page does on each answer. */
export const joiningAnswers: AnswerHandlers<"start_session" | "follow_start", Place, Step> = {
  start_session: (place, answer, { host_key }) => {
    if (place.kind !== "starting_up" || place.key !== host_key) {
      // Cancelled since. The start may have reached the Front desk after its Cancel, and its Host pays until it ends.
      return { place, effects: [askingToEnd(host_key)] };
    }
    const { speaks, pace } = place;
    switch (answer?.kind) {
      // It may have begun all the same.
      case undefined:
        return { place: { ...place, silent: true }, effects: [following(host_key, ASKED_AGAIN_AFTER)] };
      // The start, or the session already starting or live for the Group, which this page joins as a Guest's.
      case "your_session": {
        const key = answer.hosting ? host_key : answer.guest_key;
        const waiting = startingUp({ speaks, key, session: answer, pace });
        return { place: waiting.place, effects: [keeping({ key }), ...waiting.effects] };
      }
      case "all_rooms_busy":
        return { place: atStart(speaks, allRoomsBusy), effects: [forgetting(host_key)] };
      // Start offers to sign in again.
      case "signed_out":
        return { place: atStart(speaks), effects: [forgetting(host_key)] };
    }
  },
  follow_start: (place, answer, { key }, at) => {
    // The start asked about may have been cancelled since, and another started.
    if (place.kind !== "starting_up" || key !== place.key) {
      return unchanged(place);
    }
    const again = [following(key, ASKED_AGAIN_AFTER)];
    switch (answer?.kind) {
      case undefined:
        return { place, effects: again };
      case "on_its_way":
        // A session the page was in has started: the Front desk only can't reach it now.
        return { place: place.lost === null ? startUpTold(place, answer, at) : place, effects: again };
      case "ready":
        return sentIn(place, answer);
      case "start_failed":
      case "session_over":
        return { place: overUnseen(place, answer), effects: [forgetting(key)] };
    }
  },
};

// Why, when as many sessions as may run at once are starting or live.
const allRoomsBusy = "Every computer is busy. Try again in a few minutes.";

/** The page opened at `address` by someone who speaks `speaks`, the browser having kept `key`: into an Invite link's session,
 * else back into the one `key` is for, else on Start. */
export function opened(address: string, speaks: string | null, key: Kept["key"]): Step {
  const guestKey = invitedBy(address);
  if (guestKey !== null) {
    return startingUp({ speaks, key: guestKey, session: "invite_link", invited: { choosing: false } });
  }
  return key === null ? { place: atStart(speaks), effects: [] } : startingUp({ speaks, key, session: "kept_key" });
}

// The page, with what it `knows` of a start, asks how it is going in `after` seconds.
function startingUp(
  knows: Pick<StartingUp, "speaks" | "key" | "session"> & Partial<StartingUp>,
  after = 0,
): { readonly place: StartingUp; readonly effects: Step["effects"] } {
  const nothingElse = { stage: null, pace: null, invited: null, lost: null, silent: false, copied: false };
  return {
    place: { ...nothingElse, ...knows, kind: "starting_up" },
    effects: [
      following(knows.key, after),
      { kind: "later", seconds: after + SILENT_AFTER, happening: { kind: "still_unanswered" } },
    ],
  };
}

// Asking the Front desk in `after` seconds how the start of the session with `key` is going.
function following(key: string, after: number): AskEffect {
  return asking({ kind: "follow_start", key }, after);
}

// `place` once `answer` has told how its start is going, when the page's own clock read `at`.
function startUpTold(place: StartingUp, answer: OnItsWay, at: number): StartingUp {
  const { session, stage } = answer;
  return { ...place, session, stage, pace: paceTold(place.pace, answer, at) };
}

// The session `place` waits on is over, as `answer` says. A Guest's page stays and says so. Any other goes to Start, saying
// why; its Receipt is in the Account.
function overUnseen(place: StartingUp, answer: StartFailed | SessionOver): Place {
  const { key, speaks, session, stage, lost } = place;
  if (session === "invite_link" || (typeof session === "object" && !session.hosting)) {
    const mayJoin = answer.kind === "session_over" && answer.may_join;
    const cancelled = !mayJoin && stage !== null ? "ended" : null;
    return {
      kind: "session_ended",
      key,
      speaks,
      hosted: null,
      membership: mayJoin ? { kind: "offered" } : null,
      notStarted: answer.kind === "start_failed" ? "failed" : cancelled,
      wasIn: null,
    };
  }
  if (answer.kind === "start_failed") {
    return atStart(speaks, answer.why);
  }
  // The Front desk never heard of a start whose answer the page didn't get.
  const why = session === "start_tap" ? unreached : lost !== null ? endedLine : null;
  return atStart(speaks, why);
}

// The page on `place` connects to its session, now that it is ready. It says its key only once connected, as addresses are
// logged on the way.
function sentIn(place: StartingUp, { session, address }: Ready): Step {
  const { stage, silent, ...known } = place;
  return {
    place: { ...known, kind: "joining", session, address },
    effects: [
      {
        kind: "connect",
        connection: "text",
        within: ANSWERED_WITHIN,
        address: connectionAddress("text", address),
        first: { kind: "arrived", key: place.key },
      },
    ],
  };
}

/** The page on `place`, let into its session. One back after losing its connection is as it was. */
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
    membership: known.session.hosting ? null : { kind: "offered" },
  };
  return { place: session, effects: hasJoined(session) && place.speaks !== null ? [speaking(place.speaks)] : [] };
}

// The page lets go of its session and gets in again as a page opened again does, keeping what it knows. It pauses before it
// asks the Front desk, so as not to ask without end.
function afterClosed(place: Place, connection: Connection): Step {
  if (place.kind !== "joining" && place.kind !== "in_session") {
    throw new Error(`The page's ${connection} connection closed while showing ${place.kind}`);
  }
  const { speaks, key, session, invited, copied } = place;
  const recorder = place.kind === "joining" ? (place.lost ?? { kind: "waiting" }) : place.recorder;
  // A mic that was on needs a tap to come on again.
  const lost = micWanted(recorder) ? ({ kind: "off_but_wanted" } as const) : recorder;
  const again = startingUp({ speaks, key, session, invited, copied, lost }, ASKED_AGAIN_AFTER);
  return { place: again.place, effects: [...lettingGoOf(place), ...again.effects] };
}

// What You're invited says.
interface InvitedShown {
  readonly group: string;
  readonly speaks: string;
  // Whether the languages are open to choose from.
  readonly choosing: boolean;
  // What is in the way of joining, null once Join session can be tapped.
  readonly problem: string | null;
}

/** @public What You're invited says, on a Guest's page yet to tap Join session, once told whose session it is; else null. */
export function invitedShown(place: Place): InvitedShown | null {
  if (!("invited" in place) || place.invited === null || typeof place.session === "string") {
    return null;
  }
  const { invited, session } = place;
  return {
    group: session.group_name,
    speaks: spokenOn(place.speaks),
    choosing: invited.choosing,
    problem: place.speaks === null ? chooseFirst : null,
  };
}

/** What the page says while it is yet to be told what to show: nothing, then a line once the Front desk has been silent
 * for long. Null once told. */
export function unansweredShown(place: Place): { readonly line: string | null } | null {
  const waits = place.kind === "starting_up" || place.kind === "joining";
  if (!waits || startWaitedOn(place) || invitedShown(place) !== null) {
    return null;
  }
  return { line: place.kind === "starting_up" && place.silent ? stillUnreached : null };
}

function assertInvited(
  place: Place,
): asserts place is PlaceOf<"starting_up" | "joining" | "in_session"> & { readonly invited: Invited } {
  if (invitedShown(place) === null) {
    throw new Error(`The person tapped You're invited while showing ${place.kind}`);
  }
}
