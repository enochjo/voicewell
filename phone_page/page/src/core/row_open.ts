import type { AskedOnce } from "./front_desk";
import type { OpenedByATap } from "./happening";
import { type Beginning, changes, machine, type StateOf, type StepTo, stays } from "./machine";
import { type Ask, nothingAsked, rowSettled } from "./row_ask";

interface Row<Of> {
  readonly of: Of;
}

type RowStands<Of, Name extends AskedOnce> =
  | { readonly kind: "shut" }
  | { readonly kind: "open"; readonly row: Row<Of>; readonly ask: Ask<Name> };

interface RowLeadsTo {
  readonly shut: "open";
  readonly open: "shut";
}

export type RowOpen<Of extends OpenedByATap, Name extends AskedOnce = never> = StateOf<RowStands<Of, Name>, RowLeadsTo>;

export type RowAt<Kind extends "shut" | "open", Of extends OpenedByATap, Name extends AskedOnce = never> = Extract<
  RowOpen<Of, Name>,
  { readonly kind: Kind }
>;

const rows = <Of, Name extends AskedOnce>() => machine<RowStands<Of, Name>, RowLeadsTo, "shut">(null);

export const noRowOpen = <Of extends OpenedByATap, Name extends AskedOnce = never>(): Beginning<
  RowAt<"shut", Of, Name>
> => rows<Of, Name>().begins({ kind: "shut" }, []);

export function rowOpened<Of extends OpenedByATap, Name extends AskedOnce>(
  was: RowOpen<Of, Name>,
  of: Of,
): StepTo<RowAt<"open", Of, Name>> {
  switch (was.kind) {
    case "shut":
      return rows<Of, Name>().goes(was, { kind: "open", row: { of }, ask: nothingAsked<Name>() }, []);
    case "open":
      return changes(was, { row: { of }, ask: rowSettled(was.ask) }, []);
  }
}

export function rowShut<Of extends OpenedByATap, Name extends AskedOnce>(
  was: RowOpen<Of, Name>,
): StepTo<RowAt<"shut", Of, Name>> {
  switch (was.kind) {
    case "open":
      return rows<Of, Name>().goes(was, { kind: "shut" }, []);
    case "shut":
      return stays(was, []);
  }
}

export const rowTapped = <Of extends Extract<OpenedByATap, string | number>, Name extends AskedOnce>(
  was: RowOpen<Of, Name>,
  of: Of,
): StepTo<RowOpen<Of, Name>> => (openIn(was) === of ? rowShut(was) : rowOpened(was, of));

export function rowAsks<Of extends OpenedByATap, Name extends AskedOnce>(
  was: RowOpen<Of, Name>,
  moves: (ask: Ask<Name>) => StepTo<Ask<Name>>,
): StepTo<RowOpen<Of, Name>> {
  switch (was.kind) {
    case "open":
      return changes(was, { ask: moves(was.ask) }, []);
    case "shut":
      return stays(was, []);
  }
}

export const rowStill = <Of extends OpenedByATap, Name extends AskedOnce>(
  was: RowAt<"open", Of, Name>,
  of: Of,
): StepTo<RowAt<"open", Of, Name>> => changes(was, { row: { of } }, []);

export function rowIn<Of extends OpenedByATap, Name extends AskedOnce>(
  row: RowOpen<Of, Name>,
): RowAt<"open", Of, Name> | null {
  switch (row.kind) {
    case "open":
      return row;
    case "shut":
      return null;
  }
}

export const openIn = <Of extends OpenedByATap, Name extends AskedOnce>(row: RowOpen<Of, Name>): Of | null =>
  rowIn(row)?.row.of ?? null;
