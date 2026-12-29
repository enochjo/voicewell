import { type AskEffect, UNREACHED } from "./front_desk";
import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

interface What<Of extends string> {
  readonly of: Of;
}

type AskStands<Of extends string> =
  | { readonly kind: "idle"; readonly what: What<Of> }
  | { readonly kind: "asking"; readonly what: What<Of> }
  | { readonly kind: "hosting"; readonly what: What<Of> }
  | { readonly kind: "unreached"; readonly what: What<Of> };

interface AskLeadsTo {
  readonly idle: "asking" | "unreached";
  readonly asking: "idle" | "hosting" | "unreached";
  readonly hosting: "idle" | "asking";
  readonly unreached: "idle" | "asking";
}

export type Ask<Of extends string> = StateOf<AskStands<Of>>;

type AskAt<Kind extends Ask<string>["kind"], Of extends string> = Extract<Ask<Of>, { readonly kind: Kind }>;

const asks = <Of extends string>() => machine<AskStands<Of>, AskLeadsTo, "idle">(null);

export const nothingAsked = <const Of extends string>(of: Of): Beginning<AskAt<"idle", Of>> =>
  asks<Of>().begins({ kind: "idle", what: { of } }, []);

export function rowAsked<Of extends string>(was: Ask<Of>, ask: AskEffect): StepTo<AskAt<"asking", Of>> {
  switch (was.kind) {
    case "idle":
    case "hosting":
    case "unreached":
      return asks<Of>().goes(was, { kind: "asking", what: was.what }, [ask]);
    case "asking":
      return stays(was, []);
  }
}

export const rowHosting = <Of extends string>(was: AskAt<"asking", Of>): StepTo<AskAt<"hosting", Of>> =>
  asks<Of>().goes(was, { kind: "hosting", what: was.what }, []);

export function rowSettled<Of extends string>(was: Ask<Of>): StepTo<AskAt<"idle", Of>> {
  switch (was.kind) {
    case "asking":
    case "hosting":
    case "unreached":
      return asks<Of>().goes(was, { kind: "idle", what: was.what }, []);
    case "idle":
      return stays(was, []);
  }
}

export function rowUnreached<Of extends string>(was: Ask<Of>): StepTo<Ask<Of>> {
  switch (was.kind) {
    case "idle":
    case "asking":
      return asks<Of>().goes(was, { kind: "unreached", what: was.what }, []);
    case "hosting":
    case "unreached":
      return stays(was, []);
  }
}

export function rowRead<Of extends string>(was: Ask<Of>): StepTo<Ask<Of>> {
  switch (was.kind) {
    case "asking":
      return stays(was, []);
    case "idle":
    case "hosting":
    case "unreached":
      return rowSettled(was);
  }
}

export function isAsking({ kind }: Pick<Ask<string>, "kind">): boolean {
  switch (kind) {
    case "asking":
      return true;
    case "idle":
    case "hosting":
    case "unreached":
      return false;
  }
}

export const CANT_BE_UNDONE = "This can't be undone.";

export type AskShown =
  | { readonly kind: "ready"; readonly note: string | null }
  | { readonly kind: "asking"; readonly note: string };

export const askShown = (ask: Pick<Ask<string>, "kind">, whileAsking: string): AskShown =>
  isAsking(ask) ? { kind: "asking", note: whileAsking } : { kind: "ready", note: rowSays(ask, null) };

export function rowSays({ kind }: Pick<Ask<string>, "kind">, whileAsking: string | null): string | null {
  switch (kind) {
    case "idle":
      return null;
    case "asking":
      return whileAsking;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return UNREACHED;
  }
}
