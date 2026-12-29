import { type AskEffect, UNREACHED } from "./front_desk";
import { type Beginning, changes, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

interface Row<Of> {
  readonly of: Of;
}

type RowAskStands<Of> =
  | { readonly kind: "idle"; readonly row: Row<Of> }
  | { readonly kind: "asking"; readonly row: Row<Of> }
  | { readonly kind: "hosting"; readonly row: Row<Of> }
  | { readonly kind: "unreached"; readonly row: Row<Of> };

interface RowAskLeadsTo {
  readonly idle: "asking" | "unreached";
  readonly asking: "idle" | "hosting" | "unreached";
  readonly hosting: "idle" | "asking";
  readonly unreached: "idle" | "asking";
}

export type RowAsk<Of> = StateOf<RowAskStands<Of>>;

type RowAskAt<Kind extends RowAsk<unknown>["kind"], Of> = Extract<RowAsk<Of>, { readonly kind: Kind }>;

type LeadsRowAskTo<Kind extends RowAsk<unknown>["kind"], Of> = RowAskAt<Into<RowAskLeadsTo, Kind>, Of>;

const rows = <Of>() => machine<RowAskStands<Of>, RowAskLeadsTo, "idle">(null);

export const nothingAsked = <const Of>(of: Of): Beginning<RowAsk<Of>> =>
  rows<Of>().begins({ kind: "idle", row: { of } }, []);

export function rowAsked<Of>(was: RowAsk<Of>, ask: AskEffect): StepTo<RowAskAt<"asking", Of>> | null {
  switch (was.kind) {
    case "idle":
    case "hosting":
    case "unreached":
      return rows<Of>().goes(was, { kind: "asking", row: was.row }, [ask]);
    case "asking":
      return null;
  }
}

export const rowHosting = <Of>(was: LeadsRowAskTo<"hosting", Of>): StepTo<RowAskAt<"hosting", Of>> =>
  rows<Of>().goes(was, { kind: "hosting", row: was.row }, []);

export const rowSettled = <Of>(was: RowAsk<Of>): StepTo<RowAsk<Of>> => rowTurnedTo(was, was.row.of);

export function rowTurnedTo<Of>(was: RowAsk<Of>, of: Of): StepTo<RowAsk<Of>> {
  switch (was.kind) {
    case "asking":
    case "hosting":
    case "unreached":
      return rows<Of>().goes(was, { kind: "idle", row: { of } }, []);
    case "idle":
      return changes(was, { row: { of } }, []);
  }
}

export const rowStill = <Of>(was: RowAsk<Of>, of: Of): StepTo<RowAsk<Of>> => changes(was, { row: { of } }, []);

export function rowUnreached<Of>(was: RowAsk<Of>): StepTo<RowAsk<Of>> {
  switch (was.kind) {
    case "idle":
    case "asking":
      return rows<Of>().goes(was, { kind: "unreached", row: was.row }, []);
    case "hosting":
    case "unreached":
      return stays(was, []);
  }
}

export function rowRead<Of>(was: RowAsk<Of>): StepTo<RowAsk<Of>> {
  switch (was.kind) {
    case "asking":
      return stays(was, []);
    case "idle":
    case "hosting":
    case "unreached":
      return rowSettled(was);
  }
}

export function isAsking({ kind }: Pick<RowAsk<unknown>, "kind">): boolean {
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

export const askShown = (ask: Pick<RowAsk<unknown>, "kind">, whileAsking: string): AskShown =>
  isAsking(ask) ? { kind: "asking", note: whileAsking } : { kind: "ready", note: rowSays(ask, null) };

export function rowSays({ kind }: Pick<RowAsk<unknown>, "kind">, whileAsking: string | null): string | null {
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
