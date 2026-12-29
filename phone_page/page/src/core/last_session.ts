import type { HostKey, StartFailed } from "../wire/front_desk_asks";
import { UNREACHED } from "./front_desk";
import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";
import { ENDED_LINE } from "./over";

type LastStands =
  | { readonly kind: "settled" }
  | { readonly kind: "ending"; readonly key: HostKey }
  | { readonly kind: "failed"; readonly answer: StartFailed }
  | { readonly kind: "all_rooms_busy" }
  | { readonly kind: "not_a_member" }
  | { readonly kind: "unreached" }
  | { readonly kind: "over" };

interface LastLeadsTo {
  readonly settled: never;
  readonly ending: "settled";
  readonly failed: "settled";
  readonly all_rooms_busy: "settled";
  readonly not_a_member: "settled";
  readonly unreached: "settled";
  readonly over: "settled";
}

export type LastSession = StateOf<LastStands, LastLeadsTo>;

type LastAt<Kind extends LastSession["kind"]> = Extract<LastSession, { readonly kind: Kind }>;

const { begins, goes } = machine<LastStands, LastLeadsTo, LastSession["kind"]>(null);

export type LastBegun = Beginning<LastSession>;

export const lastSettled: Beginning<LastAt<"settled">> = begins({ kind: "settled" }, []);

export const lastEnding = (key: HostKey): Beginning<LastAt<"ending">> => begins({ kind: "ending", key }, []);

export const lastFailed = (answer: StartFailed): Beginning<LastAt<"failed">> => begins({ kind: "failed", answer }, []);

export const lastFoundNoRoom: Beginning<LastAt<"all_rooms_busy">> = begins({ kind: "all_rooms_busy" }, []);

export const lastWasNoMembers: Beginning<LastAt<"not_a_member">> = begins({ kind: "not_a_member" }, []);

export const lastUnreached: Beginning<LastAt<"unreached">> = begins({ kind: "unreached" }, []);

export const lastOver: Beginning<LastAt<"over">> = begins({ kind: "over" }, []);

export function lastEnded(was: LastSession, key: HostKey): StepTo<LastSession> {
  switch (was.kind) {
    case "ending":
      return was.key === key ? goes(was, { kind: "settled" }, []) : stays(was, []);
    case "settled":
    case "failed":
    case "all_rooms_busy":
    case "not_a_member":
    case "unreached":
    case "over":
      return stays(was, []);
  }
}

export function lastForgotten(was: LastSession): StepTo<LastSession> {
  switch (was.kind) {
    case "settled":
    case "ending":
      return stays(was, []);
    case "failed":
    case "all_rooms_busy":
    case "not_a_member":
    case "unreached":
    case "over":
      return goes(was, { kind: "settled" }, []);
  }
}

export function isEnding({ kind }: LastSession): boolean {
  switch (kind) {
    case "ending":
      return true;
    case "settled":
    case "failed":
    case "all_rooms_busy":
    case "not_a_member":
    case "unreached":
    case "over":
      return false;
  }
}

export function lastSays(last: LastSession): string | null {
  switch (last.kind) {
    case "settled":
      return null;
    case "ending":
      return "Ending your last session.";
    case "failed":
      return last.answer.why;
    case "all_rooms_busy":
      return "Every computer is busy. Try again in a few minutes.";
    case "not_a_member":
      return "You're no longer a Member of that Group. Start with another.";
    case "unreached":
      return UNREACHED;
    case "over":
      return ENDED_LINE;
  }
}
