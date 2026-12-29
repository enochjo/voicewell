import type { EffectAtAnyTime } from "./effect";
import { SILENT_AFTER_SECONDS, STILL_UNREACHED } from "./front_desk";
import type { AskDue, Due } from "./happening";
import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type PatienceStands = { readonly kind: "awaiting" } | { readonly kind: "silent" };

interface PatienceLeadsTo {
  readonly awaiting: "silent";
  readonly silent: "awaiting";
}

export type Patience = StateOf<PatienceStands, PatienceLeadsTo>;

type PatienceAt<Kind extends Patience["kind"]> = Extract<Patience, { readonly kind: Kind }>;

const { begins, goes } = machine<PatienceStands, PatienceLeadsTo, "awaiting">(null);

export const awaitingAnswer: Beginning<PatienceAt<"awaiting">> = begins({ kind: "awaiting" }, []);

export function fellSilent(was: Patience): StepTo<PatienceAt<"silent">> {
  switch (was.kind) {
    case "awaiting":
      return goes(was, { kind: "silent" }, []);
    case "silent":
      return stays(was, []);
  }
}

export function wasAnswered(was: Patience): StepTo<PatienceAt<"awaiting">> {
  switch (was.kind) {
    case "silent":
      return goes(was, { kind: "awaiting" }, []);
    case "awaiting":
      return stays(was, []);
  }
}

export const silenceAfter = (seconds: number, happening: Exclude<Due, AskDue>): EffectAtAnyTime => ({
  kind: "later",
  seconds: seconds + SILENT_AFTER_SECONDS,
  happening,
});

export function isSilent({ kind }: Patience): boolean {
  switch (kind) {
    case "silent":
      return true;
    case "awaiting":
      return false;
  }
}

export const unreachedSays = (patience: Patience): string | null => (isSilent(patience) ? STILL_UNREACHED : null);
