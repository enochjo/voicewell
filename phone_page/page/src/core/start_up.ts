import { FIRST_START_SECONDS, type OnItsWay } from "../wire/front_desk_asks";
import type { HostKey } from "../wire/keys";
import { type PageHeld, pageIn } from "./held";
import { hostKeyOf, isHeardOf, type Place, type PlaceOf, type StartUpPace } from "./place";

export interface FillingShown {
  readonly kind: "filling";
  readonly status: string;
  readonly filled: number;
  readonly cancellable: boolean;
}

type StartUpShown = FillingShown | { readonly kind: "ready" };

export function startUpShown(page: PageHeld, at: number): StartUpShown | null {
  return startUpOf(pageIn(page).place, at);
}

function startUpOf(place: Place, at: number): StartUpShown | null {
  if (place.kind === "start" || place.kind === "session_ended" || place.invited !== null) {
    return null;
  }
  if (place.kind === "in_session") {
    return place.recorder.kind === "waiting" ? { kind: "ready" } : null;
  }
  return place.session.kind === "kept_key" ? null : fillingOf(place, at);
}

type Coming = PlaceOf<"starting_up" | "joining">;

function fillingOf(place: Coming, at: number): FillingShown {
  return {
    kind: "filling",
    ...progressOf(place, at),
    cancellable: keyToCancel(place) !== null,
  };
}

function progressOf(place: Coming, at: number): Pick<FillingShown, "status" | "filled"> {
  if (place.lost !== null) {
    return { status: LOST, filled: FILLED_AT_MOST };
  }
  if (place.kind === "joining") {
    return { status: STARTING, filled: place.pace === null ? FILLED_AT_MOST : filledAt(place.pace, at) };
  }
  const unheard = !isHeardOf(place.session) && place.silent;
  return { status: unheard ? UNREACHED : STARTING, filled: filledAt(place.pace, at) };
}

export function keyToCancel({ pace, session }: Coming): HostKey | null {
  return pace === null ? null : hostKeyOf(session);
}

export function isShownFilling(page: PageHeld): boolean {
  return startUpShown(page, 0)?.kind === "filling";
}

export function startWaitedOn(place: Place): boolean {
  return startUpOf(place, 0) !== null;
}

const UNREACHED = "Trying to reach Voicewell";

const STARTING = "Starting";

const LOST = "Connection lost. Reconnecting.";

const ON_PACE_UNTIL = 0.8;
const FILLED_AT_MOST = 0.95;

export function paceAtFirst(at: number): StartUpPace {
  return { since: at, expectedSeconds: FIRST_START_SECONDS };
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
