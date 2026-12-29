import { FIRST_START_SECONDS, type OnItsWay } from "../wire/front_desk_asks";
import { type Beginning, changes, machine, type StateOf, type StepTo, stays } from "./machine";

type PaceStands =
  | { readonly kind: "untold" }
  | { readonly kind: "on_pace"; readonly since: number; readonly expectedSeconds: number }
  | { readonly kind: "reconnecting" };

interface PaceLeadsTo {
  readonly untold: "on_pace" | "reconnecting";
  readonly on_pace: "reconnecting";
  readonly reconnecting: never;
}

export type Pace = StateOf<PaceStands, PaceLeadsTo>;

type PaceAt<Kind extends Pace["kind"]> = Extract<Pace, { readonly kind: Kind }>;

const { begins, goes } = machine<PaceStands, PaceLeadsTo, Pace["kind"]>(null);

export const paceUntold: Beginning<PaceAt<"untold">> = begins({ kind: "untold" }, []);

export const paceOfFirstStart = (since: number): Beginning<PaceAt<"on_pace">> =>
  begins({ kind: "on_pace", since, expectedSeconds: FIRST_START_SECONDS }, []);

export const reconnectingAtOnce: Beginning<PaceAt<"reconnecting">> = begins({ kind: "reconnecting" }, []);

export function reconnectingFrom(was: Pace): StepTo<PaceAt<"reconnecting">> {
  switch (was.kind) {
    case "untold":
    case "on_pace":
      return goes(was, { kind: "reconnecting" }, []);
    case "reconnecting":
      return stays(was, []);
  }
}

type PaceTold = Pick<OnItsWay, "elapsed_seconds" | "expected_seconds">;

export function paceTold(
  was: PaceAt<"untold" | "on_pace">,
  { expected_seconds: expectedSeconds, elapsed_seconds: elapsed }: PaceTold,
  at: number,
): StepTo<PaceAt<"on_pace">> {
  const since = at - elapsed;
  switch (was.kind) {
    case "untold":
      return goes(was, { kind: "on_pace", since, expectedSeconds }, []);
    case "on_pace": {
      const asFar = at - ((at - was.since) / was.expectedSeconds) * expectedSeconds;
      return changes(was, { since: Math.min(since, was.since, asFar), expectedSeconds }, []);
    }
  }
}

const ON_PACE_UNTIL = 0.8;
export const FILLED_AT_MOST = 0.95;

export function filledAt({ since, expectedSeconds }: PaceAt<"on_pace">, at: number): number {
  const onPace = Math.max(0, at - since) / expectedSeconds;
  if (onPace <= ON_PACE_UNTIL) {
    return onPace;
  }
  const left = 1 - ON_PACE_UNTIL;
  return 1 - left / (1 + (onPace - ON_PACE_UNTIL) / left);
}
