import { UNREACHED } from "./front_desk";
import { type Beginning, type Into, machine, type StateOf } from "./machine";

type RowAskStands =
  | { readonly kind: "idle" }
  | { readonly kind: "asking" }
  | { readonly kind: "hosting" }
  | { readonly kind: "unreached" };

interface RowAskLeadsTo {
  readonly idle: "asking" | "unreached";
  readonly asking: "idle" | "hosting" | "unreached";
  readonly hosting: "idle" | "asking";
  readonly unreached: "idle" | "asking";
}

export type RowAsk = StateOf<RowAskStands>;

type RowAskAt<Kind extends RowAsk["kind"]> = Extract<RowAsk, { readonly kind: Kind }>;

type LeadsRowAskTo<Kind extends RowAsk["kind"]> = RowAskAt<Into<RowAskLeadsTo, Kind>>;

const { begins, goes } = machine<RowAskStands, RowAskLeadsTo, "idle">();

export const nothingAsked: Beginning<RowAskAt<"idle">> = begins({ kind: "idle" });

export function rowAsked(was: RowAsk): RowAskAt<"asking"> | null {
  switch (was.kind) {
    case "idle":
    case "hosting":
    case "unreached":
      return goes(was, { kind: "asking" });
    case "asking":
      return null;
  }
}

export const rowHosting = (was: LeadsRowAskTo<"hosting">): RowAskAt<"hosting"> => goes(was, { kind: "hosting" });

export function rowSettled(was: RowAsk): RowAskAt<"idle"> {
  switch (was.kind) {
    case "asking":
    case "hosting":
    case "unreached":
      return goes(was, { kind: "idle" });
    case "idle":
      return was;
  }
}

export function rowUnreached(was: RowAsk): RowAsk {
  switch (was.kind) {
    case "idle":
    case "asking":
      return goes(was, { kind: "unreached" });
    case "hosting":
    case "unreached":
      return was;
  }
}

export function rowRead(was: RowAsk): RowAsk {
  switch (was.kind) {
    case "asking":
      return was;
    case "idle":
    case "hosting":
    case "unreached":
      return rowSettled(was);
  }
}

export const CANT_BE_UNDONE = "This can't be undone.";

export const isAsking = ({ kind }: RowAsk): boolean => kind === "asking";

export type AskShown =
  | { readonly kind: "ready"; readonly note: string | null }
  | { readonly kind: "asking"; readonly note: string };

export const askShown = (ask: RowAsk, whileAsking: string): AskShown =>
  isAsking(ask) ? { kind: "asking", note: whileAsking } : { kind: "ready", note: rowSays(ask, null) };

export function rowSays({ kind }: RowAsk, whileAsking: string | null): string | null {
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
