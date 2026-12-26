import { firstStartSeconds, type OnItsWay, type StartStage } from "../world/front_desk_asks";
import { conversationOn } from "./conversation";
import { whereSoundGoes } from "./mic";
import type { ConversationPart, Place, StartingUp, StartUpPace } from "./place";

type StartUpShown =
  | {
      readonly kind: "filling";
      readonly status: string;
      readonly filled: number;
      readonly cancellable: boolean;
      readonly micAsks: string | null;
    }
  | { readonly kind: "ready"; readonly micAsks: string };

export function startUpShown(place: Place, at: number): StartUpShown | null {
  if (place.kind === "start" || place.kind === "session_ended" || place.invited !== null) {
    return null;
  }
  if (place.kind === "in_session") {
    return place.recorder.kind === "waiting" ? { kind: "ready", micAsks: whereSoundGoes(place.session.hosting) } : null;
  }
  if (place.session === "kept_key") {
    return null;
  }
  const alreadyAsked = place.lost !== null && place.lost.kind !== "waiting";
  const micAsks = alreadyAsked ? null : whereSoundGoes(isHosts(place.session));
  const filling = (status: string, filled: number) =>
    ({ kind: "filling", status, filled, cancellable: cancellable(place), micAsks }) as const;
  if (place.lost !== null) {
    return filling(LOST, FILLED_AT_MOST);
  }
  if (place.kind === "joining") {
    return filling(STARTING, place.pace === null ? FILLED_AT_MOST : filledAt(place.pace, at));
  }
  const unheard = typeof place.session === "string" && place.silent;
  return filling(unheard ? UNREACHED : STAGES[place.stage ?? "renting"], filledAt(place.pace, at));
}

export function cancellable(place: Place): boolean {
  if ((place.kind !== "starting_up" && place.kind !== "joining") || place.pace === null) {
    return false;
  }
  return isHosts(place.session);
}

function isHosts(session: StartingUp["session"]): boolean {
  return typeof session === "string" ? session === "start_tap" : session.hosting;
}

export function startUpFills(place: Place): boolean {
  return startUpShown(place, 0)?.kind === "filling";
}

export function startWaitedOn(place: Place): boolean {
  return startUpShown(place, 0) !== null;
}

export function conversationShown(place: Place): ConversationPart | null {
  return startWaitedOn(place) ? null : conversationOn(place);
}

const UNREACHED = "Trying to reach Voicewell";

const STAGES: Record<StartStage, string> = {
  renting: "Finding a computer",
  setting_up: "Setting up the computer",
};
const STARTING = "Starting the session";

const LOST = "Connection lost. Reconnecting.";

const ON_PACE_UNTIL = 0.8;
const FILLED_AT_MOST = 0.95;

export function paceAtFirst(at: number): StartUpPace {
  return { since: at, expectedSeconds: firstStartSeconds };
}

export function paceTold(was: StartUpPace | null, answer: OnItsWay, at: number): StartUpPace {
  const { expected_seconds: expectedSeconds, elapsed_seconds: elapsed } = answer;
  const since = at - elapsed;
  if (was === null) {
    return { since, expectedSeconds };
  }
  const asFar = at - ((at - was.since) / was.expectedSeconds) * expectedSeconds;
  return { since: Math.min(since, was.since, asFar), expectedSeconds };
}

function filledAt(pace: StartUpPace | null, at: number): number {
  if (pace === null) {
    return 0;
  }
  const onPace = Math.max(0, at - pace.since) / pace.expectedSeconds;
  if (onPace <= ON_PACE_UNTIL) {
    return onPace;
  }
  const left = 1 - ON_PACE_UNTIL;
  return 1 - left / (1 + (onPace - ON_PACE_UNTIL) / left);
}
