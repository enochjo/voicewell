import { type Asked, type AskedOnce, UNREACHED } from "./front_desk";
import { type AsksFor, type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type AskStands =
  | { readonly kind: "idle" }
  | { readonly kind: "asking" }
  | { readonly kind: "hosting" }
  | { readonly kind: "unreached" };

interface AskLeadsTo {
  readonly idle: "asking" | "unreached";
  readonly asking: "idle" | "hosting" | "unreached";
  readonly hosting: "idle" | "asking";
  readonly unreached: "idle" | "asking";
}

interface AskHolds<Name extends AskedOnce> {
  readonly asking: AsksFor<Name>;
}

export type Ask<Name extends AskedOnce> = StateOf<AskStands, AskLeadsTo, AskHolds<Name>>;

type AskAt<Kind extends Ask<AskedOnce>["kind"], Name extends AskedOnce> = Extract<Ask<Name>, { readonly kind: Kind }>;

const asks = <Name extends AskedOnce>() => machine<AskStands, AskLeadsTo, "idle", AskHolds<Name>>(null);

export const nothingAsked = <Name extends AskedOnce>(): Beginning<AskAt<"idle", Name>> =>
  asks<Name>().begins({ kind: "idle" }, []);

export function rowAsked<Name extends AskedOnce>(was: Ask<Name>, asked: Asked<Name>): StepTo<AskAt<"asking", Name>> {
  switch (was.kind) {
    case "idle":
    case "hosting":
    case "unreached":
      return asks<Name>().goes(was, { kind: "asking" }, [{ kind: "ask_front_desk", asked }]);
    case "asking":
      return stays(was, []);
  }
}

export const rowHosting = <Name extends AskedOnce>(was: AskAt<"asking", Name>): StepTo<AskAt<"hosting", Name>> =>
  asks<Name>().goes(was, { kind: "hosting" }, []);

export function rowSettled<Name extends AskedOnce>(was: Ask<Name>): StepTo<AskAt<"idle", Name>> {
  switch (was.kind) {
    case "asking":
    case "hosting":
    case "unreached":
      return asks<Name>().goes(was, { kind: "idle" }, []);
    case "idle":
      return stays(was, []);
  }
}

export function rowUnreached<Name extends AskedOnce>(was: Ask<Name>): StepTo<Ask<Name>> {
  switch (was.kind) {
    case "idle":
    case "asking":
      return asks<Name>().goes(was, { kind: "unreached" }, []);
    case "hosting":
    case "unreached":
      return stays(was, []);
  }
}

export function rowRead<Name extends AskedOnce>(was: Ask<Name>): StepTo<Ask<Name>> {
  switch (was.kind) {
    case "asking":
      return stays(was, []);
    case "idle":
    case "hosting":
    case "unreached":
      return rowSettled(was);
  }
}

export function isAsking({ kind }: Pick<Ask<AskedOnce>, "kind">): boolean {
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

export const askShown = (ask: Pick<Ask<AskedOnce>, "kind">, whileAsking: string): AskShown =>
  isAsking(ask) ? { kind: "asking", note: whileAsking } : { kind: "ready", note: rowSays(ask, null) };

export function rowSays({ kind }: Pick<Ask<AskedOnce>, "kind">, whileAsking: string | null): string | null {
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
