// How a start is going: what the page says of it until the session is joined, and how far along it shows.
import type { OnItsWay, StartStage } from "../world/front_desk_asks";
import type { Place } from "./place";

/** How fast a start-up is taken to go: when it began, by the page's own clock in seconds, and how long it should take. */
export interface StartUpPace {
  readonly since: number;
  readonly expectedSeconds: number;
}

// How a start is going, `filled` from 0 to 1 of the way; or ready, waiting for the one tap.
type StartUpShown =
  | { readonly kind: "filling"; readonly status: string; readonly filled: number; readonly cancellable: boolean }
  | { readonly kind: "ready" };

/** @public How the start `place` waits on is going when the page's own clock reads `at`. Null on a place that isn't waiting,
 * on You're invited, and on a page opened again until it is told of its session. */
export function startUpShown(place: Place, at: number): StartUpShown | null {
  if (place.kind === "start" || place.kind === "session_ended" || place.invited !== null) {
    return null;
  }
  if (place.kind === "in_session") {
    return place.recorder.kind === "waiting" ? { kind: "ready" } : null;
  }
  // Its session may be over, so nothing shows that may vanish.
  if (place.session === "kept_key") {
    return null;
  }
  const filling = (status: string, filled: number) =>
    ({ kind: "filling", status, filled, cancellable: cancellable(place) }) as const;
  if (place.lost !== null) {
    return filling(LOST, FILLED_AT_MOST);
  }
  if (place.kind === "joining") {
    return filling(STARTING, place.pace === null ? FILLED_AT_MOST : filledAt(place.pace, at));
  }
  const unheard = typeof place.session === "string" && place.silent;
  return filling(unheard ? UNREACHED : STAGES[place.stage ?? "renting"], filledAt(place.pace, at));
}

/** Whether `place` waits on a start its Host may cancel. A page getting back into a session, or opened again once it was
 * ready, saw no start, and others may be in there. */
export function cancellable(place: Place): boolean {
  if ((place.kind !== "starting_up" && place.kind !== "joining") || place.pace === null) {
    return false;
  }
  return typeof place.session === "string" ? place.session === "start_tap" : place.session.hosting;
}

/** Whether `place` waits on a start, however far that has got. */
export function startWaitedOn(place: Place): boolean {
  // What is waited on never hangs on the time.
  return startUpShown(place, 0) !== null;
}

// What a start whose answer was lost says. Short, as it shares its line with Cancel.
const UNREACHED = "Trying to reach Voicewell";

// What a start says of itself, in order, then once the page connects to the session.
const STAGES: Record<StartStage, string> = {
  renting: "Finding a computer",
  setting_up: "Setting up the computer",
};
const STARTING = "Starting the session";

const LOST = "Connection lost. Reconnecting.";

// How far a start has got when it stops going at pace and starts slowing. Guessed.
const ON_PACE_UNTIL = 0.8;
// How far it shows on a page with no start-up to follow, sent in at once or getting back in. Guessed.
const FILLED_AT_MOST = 0.95;

// How long a start-up is taken to last, in seconds, until the Front desk says how long recent ones took.
// Guessed: those timed in November 2026 took 104 to 235.
const EXPECTED_AT_FIRST_SECONDS = 180;

/** The pace of a start just asked for, at `at`. */
export function paceAtFirst(at: number): StartUpPace {
  return { since: at, expectedSeconds: EXPECTED_AT_FIRST_SECONDS };
}

/** The pace of a start the Front desk has told of in `answer`, at `at`. It never shows less far than the pace it `was`
 * going at did, null for none. */
export function paceTold(was: StartUpPace | null, answer: OnItsWay, at: number): StartUpPace {
  const { expected_seconds: expectedSeconds, elapsed_seconds: elapsed } = answer;
  const since = at - elapsed;
  if (was === null) {
    return { since, expectedSeconds };
  }
  const asFar = at - ((at - was.since) / was.expectedSeconds) * expectedSeconds;
  return { since: Math.min(since, was.since, asFar), expectedSeconds };
}

// How far a start at `pace` shows at `at`, from 0 to 1: on pace, then slowing as it runs long, so it keeps moving and never
// fills.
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
