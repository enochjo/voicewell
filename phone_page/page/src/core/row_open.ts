import { type Beginning, changes, machine, type StateOf, type StepTo, stays } from "./machine";
import { type Ask, nothingAsked, rowSettled } from "./row_ask";

interface Row<Of> {
  readonly of: Of;
}

type RowStands<Of> =
  | { readonly kind: "shut" }
  | { readonly kind: "open"; readonly row: Row<Of>; readonly ask: Ask<"row"> };

interface RowLeadsTo {
  readonly shut: "open";
  readonly open: "shut";
}

export type RowOpen<Of> = StateOf<RowStands<Of>>;

export type RowAt<Kind extends RowOpen<unknown>["kind"], Of> = Extract<RowOpen<Of>, { readonly kind: Kind }>;

const rows = <Of>() => machine<RowStands<Of>, RowLeadsTo, "shut">(null);

export const noRowOpen = <Of>(): Beginning<RowAt<"shut", Of>> => rows<Of>().begins({ kind: "shut" }, []);

export function rowOpened<Of>(was: RowOpen<Of>, of: Of): StepTo<RowAt<"open", Of>> {
  switch (was.kind) {
    case "shut":
      return rows<Of>().goes(was, { kind: "open", row: { of }, ask: nothingAsked("row") }, []);
    case "open":
      return changes(was, { row: { of }, ask: rowSettled(was.ask) }, []);
  }
}

export function rowShut<Of>(was: RowOpen<Of>): StepTo<RowAt<"shut", Of>> {
  switch (was.kind) {
    case "open":
      return rows<Of>().goes(was, { kind: "shut" }, []);
    case "shut":
      return stays(was, []);
  }
}

export function rowAsks<Of>(was: RowOpen<Of>, moves: (ask: Ask<"row">) => StepTo<Ask<"row">>): StepTo<RowOpen<Of>> {
  switch (was.kind) {
    case "open":
      return changes(was, { ask: moves(was.ask) }, []);
    case "shut":
      return stays(was, []);
  }
}

export const rowStill = <Of>(was: RowAt<"open", Of>, of: Of): StepTo<RowAt<"open", Of>> =>
  changes(was, { row: { of } }, []);

export function rowIn<Of>(row: RowOpen<Of>): RowAt<"open", Of> | null {
  switch (row.kind) {
    case "open":
      return row;
    case "shut":
      return null;
  }
}
