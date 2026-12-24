// The one reader of what arrives from the Front desk and the session: it is taken only when it is exactly a record that may
// arrive there. The records are generated into front_desk_asks.ts and session_messages.ts.

/** @public What a field holds. Records are named by their kinds. */
export type FieldType =
  | "text"
  | "number"
  | "whole number"
  | "yes or no"
  | { readonly words: readonly string[] }
  | { readonly records: readonly string[] }
  | { readonly list: FieldType }
  | { readonly orNone: FieldType };

/** @public What each field of a record holds, but its kind, by the record's kind. */
export type Records = Readonly<Record<string, Readonly<Record<string, FieldType>>>>;

interface AnyRecord {
  readonly kind: string;
}

/** @public What may arrive in one place: any one record of `kinds`, each listed in `records`. */
export interface OneOf<One extends AnyRecord> {
  readonly records: Records;
  readonly kinds: readonly One["kind"][];
}

/** @public The type of what may arrive as `Expected`, a OneOf. */
export type OneIn<Expected> = Expected extends OneOf<infer One> ? One : never;

/** @public What may arrive in one place. Only the generated files make one. */
export function oneOf<One extends AnyRecord>(records: Records, kinds: readonly One["kind"][]): OneOf<One> {
  return { records, kinds };
}

/** @public The record that `text`, as received, is, when it is exactly one of `expected`, with each of its fields and no
 * other. Null for anything else. */
export function read<One extends AnyRecord>(text: string, { records, kinds }: OneOf<One>): One | null {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  return isRecord(value, kinds, records) ? (value as One) : null;
}

function isRecord(value: unknown, kinds: readonly string[], records: Records): boolean {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const { kind, ...given } = value as Readonly<Record<string, unknown>>;
  const fields = typeof kind === "string" && kinds.includes(kind) ? records[kind] : undefined;
  return (
    fields !== undefined &&
    Object.keys(given).length === Object.keys(fields).length &&
    Object.entries(fields).every(([name, type]) => holds(type, given[name], records))
  );
}

function holds(type: FieldType, value: unknown, records: Records): boolean {
  switch (type) {
    case "text":
      return typeof value === "string";
    case "number":
      return Number.isFinite(value);
    case "whole number":
      return Number.isInteger(value);
    case "yes or no":
      return typeof value === "boolean";
  }
  if ("orNone" in type) {
    return value === null || holds(type.orNone, value, records);
  }
  if ("list" in type) {
    return Array.isArray(value) && value.every((one) => holds(type.list, one, records));
  }
  if ("words" in type) {
    return typeof value === "string" && type.words.includes(value);
  }
  return isRecord(value, type.records, records);
}
