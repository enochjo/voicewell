// Getting a Phone into its session: opening, waiting to be sent in and joining; and all again once its connection drops.
import {
  type Arrival,
  arrivalPath,
  connectionAddress,
  type GettingAGpu,
  type GuestsPhone,
  type GuestWayIn,
  type HostsPhone,
  markHeader,
  type SessionGone,
  type SessionJustEnded,
  type SettingUp,
  type StartFailed,
  type WayIn,
} from "../world/phone_link";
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
import { invitedBy, inviteTo } from "./invitation";
import { chooseFirst, chosen, speaking, spokenOn } from "./languages";
import { offeredTo } from "./membership";
import { menuShut } from "./menu";
import { joinedRecording } from "./mic";
import { atStart, type Connection, hasJoined, type Invited, micWanted, type Place, type PlaceOf } from "./place";
import { paceTold, startWaitedOn } from "./start_up";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

/** Something that happened to a page on its way into a session, or back into it. */
export type JoiningHappening =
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
  still_unanswered: (place) =>
    place.kind === "starting_up" ? { place: { ...place, silent: true }, effects: [] } : unchanged(place),
  join_tapped: (place) => {
    assertInvited(place);
    const joined = { ...place, speaks: chosen(place.speaks), invited: null };
    return joined.kind === "in_session" ? joinedRecording(joined) : { place: joined, effects: [] };
  },
  invited_languages_tapped: (place) => {
    assertInvited(place);
    const { invited } = place;
    return { place: { ...place, invited: { ...invited, choosing: !invited.choosing } }, effects: [] };
  },
  connection_closed: (place, { connection }) => afterClosed(place, connection),
};

/** What the page does on each answer. */
export const joiningAnswers: AnswerHandlers<"start_progress", Place, Step> = {
  start_progress: (place, answer, { headers, at }) => {
    // The start asked about may have been cancelled since, and another started.
    if (place.kind !== "starting_up" || headers[markHeader] !== place.mark) {
      return unchanged(place);
    }
    const again = [askingProgress(place.mark, ASKED_AGAIN_AFTER)];
    switch (answer?.kind) {
      case undefined:
        return { place, effects: again };
      case "getting_a_gpu":
      case "setting_up":
        // A session the page was sent into has started: the Front desk only can't reach it now.
        return { place: place.lost === null ? startUpTold(place, answer, at) : place, effects: again };
      case "way_in":
      case "guest_way_in":
        return sentIn(place, answer);
      case "start_failed":
      case "session_gone":
      case "session_just_ended":
        return overUnseen(place, answer);
    }
  },
};

/** The page opened at `address` by someone who speaks `speaks`, having kept the mark of the last session it was starting or
 * in, or null for none: into an Invite link's session, else back into the one it keeps a mark for, else on Start. */
export function opened(address: string, speaks: string | null, keptMark: string | null): Step {
  const invitation = invitedBy(address);
  if (invitation !== null) {
    const invited = { groupName: null, choosing: false };
    return startingUp({ speaks, mark: invitation.invite, inviting: invitation, invited });
  }
  return keptMark === null ? { place: atStart(speaks), effects: [] } : startingUp({ speaks, mark: keptMark });
}

type StartingUp = PlaceOf<"starting_up">;

/** The page, with what it `knows` of a start, asks how it is going in `after` seconds. */
export function startingUp(knows: Pick<StartingUp, "speaks" | "mark"> & Partial<StartingUp>, after = 0): Step {
  const nothingKnown = { stage: null, pace: null, hosting: false, inviting: null, invited: null, lost: null };
  return {
    place: { ...nothingKnown, silent: false, ...knows, kind: "starting_up" },
    effects: [
      askingProgress(knows.mark, after),
      { kind: "later", seconds: after + SILENT_AFTER, happening: { kind: "still_unanswered" } },
    ],
  };
}

/** Asking the Front desk in `after` seconds how the start with `mark` is going. */
export function askingProgress(mark: string, after: number): AskEffect<"start_progress"> {
  return asking("start_progress", { [markHeader]: mark }, after);
}

// `place` once `answer` has told how its start is going, when the page's own clock read `at`.
function startUpTold(place: StartingUp, answer: GettingAGpu | SettingUp, at: number): StartingUp {
  return {
    ...place,
    hosting: answer.hosting,
    // A page just reopened is told its Invite link; any other shows it already.
    inviting: place.inviting ?? inviteTo(answer),
    invited: place.invited === null ? null : { ...place.invited, groupName: answer.group_name },
    stage: answer.kind,
    pace: paceTold(place.pace, answer, at),
  };
}

// The session `place` waits on is over, as `answer` says. A Guest's page stays and says so. Any other goes to Start, saying
// why; its Receipt is in the Account.
function overUnseen(place: StartingUp, answer: StartFailed | SessionGone | SessionJustEnded): Step {
  const { speaks, hosting, stage, inviting, lost } = place;
  // Only a Guest's page knows the Invite link without hosting; one reopened with its mark knows neither until told.
  if (!hosting && inviting !== null) {
    const failed = answer.kind === "start_failed" ? "failed" : null;
    const cancelled = answer.kind === "session_gone" && stage !== null ? "ended" : null;
    const membership = answer.kind === "session_just_ended" ? offeredTo(answer) : null;
    return {
      place: {
        kind: "session_ended",
        speaks,
        hosted: null,
        membership,
        notStarted: failed ?? cancelled,
        conversation: null,
        inviting: null,
      },
      effects: [],
    };
  }
  if (answer.kind === "start_failed") {
    return { place: atStart(speaks, answer.why), effects: [] };
  }
  // The Front desk never heard of a start its Host's page got no answer to.
  const neverBegan = hosting && inviting === null;
  return { place: atStart(speaks, neverBegan ? unreached : lost !== null ? endedLine : null), effects: [] };
}

// The page on `place` connects to its session, as `wayIn` lets it.
function sentIn(place: StartingUp, wayIn: WayIn | GuestWayIn): Step {
  const { stage, silent, ...known } = place;
  const hosting = wayIn.kind === "way_in";
  const arrival: Arrival = hosting ? { host_pass: wayIn.host_pass } : { invite: wayIn.invite };
  const address = connectionAddress(wayIn.session_address, arrivalPath(arrival));
  return {
    place: {
      ...known,
      kind: "joining",
      sessionAddress: wayIn.session_address,
      hosting,
      inviting: place.inviting ?? inviteTo(wayIn),
      membership: hosting ? null : offeredTo(wayIn),
    },
    effects: [{ kind: "connect", connection: "text", within: ANSWERED_WITHIN, address }],
  };
}

/** The page on `place`, let into its session as `message` says. One back after losing its connection is as it was. */
export function letIn(place: Place, message: HostsPhone | GuestsPhone): Step {
  assertShowing(place, "joining");
  const { sessionAddress, pace, lost, ...known } = place;
  const session: PlaceOf<"in_session"> = {
    ...known,
    kind: "in_session",
    audioAddress: connectionAddress(sessionAddress, message.audio_path),
    groupName: message.group_name,
    hosting: message.kind === "hosts_phone",
    invited: place.invited === null ? null : { ...place.invited, groupName: message.group_name },
    here: 0,
    conversation: nothingSaid,
    menu: menuShut,
    recorder: lost ?? { kind: "waiting" },
    creditsLow: false,
  };
  return { place: session, effects: hasJoined(session) && place.speaks !== null ? [speaking(place.speaks)] : [] };
}

// The page lets go of its session and gets in again as a page opened again does, keeping what it knows. It pauses before it
// asks the Front desk, so as not to ask without end.
function afterClosed(place: Place, connection: Connection): Step {
  if (place.kind !== "joining" && place.kind !== "in_session") {
    throw new Error(`The page's ${connection} connection closed while showing ${place.kind}`);
  }
  const { speaks, mark, hosting, inviting, invited } = place;
  const recorder = place.kind === "joining" ? (place.lost ?? { kind: "waiting" }) : place.recorder;
  // A mic that was on needs a tap to come on again.
  const lost = micWanted(recorder) ? ({ kind: "off_but_wanted" } as const) : recorder;
  const again = startingUp({ speaks, mark, hosting, inviting, invited, lost }, ASKED_AGAIN_AFTER);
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
  const invited = "invited" in place ? place.invited : null;
  if (!("speaks" in place) || invited === null || invited.groupName === null) {
    return null;
  }
  return {
    group: invited.groupName,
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
