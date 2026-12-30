declare const NAMED: unique symbol;

export type Named<Base, Name extends string> = Base & { readonly [NAMED]: Name };

export function named<One extends Named<string | number, string>>(plain: One extends string ? string : number): One {
  return plain as One;
}

type FieldType =
  | "text"
  | "number"
  | "whole number"
  | "yes or no"
  | { readonly words: readonly string[] }
  | { readonly records: readonly string[] }
  | { readonly list: FieldType }
  | { readonly orNone: FieldType };

export type Records = Readonly<Record<string, Readonly<Record<string, FieldType>>>>;

interface AnyRecord {
  readonly kind: string;
}

export type ByKind<Each extends AnyRecord> = { readonly [One in Each as One["kind"]]: One };

export interface OneOf<One extends AnyRecord> {
  readonly records: Records;
  readonly kinds: readonly One["kind"][];
}

export type OneIn<Expected> = Expected extends OneOf<infer One> ? One : never;

export function oneOf<One extends AnyRecord>(records: Records, kinds: readonly One["kind"][]): OneOf<One> {
  return { records, kinds };
}

export function read<One extends AnyRecord>(text: string, { records, kinds }: OneOf<One>): One | null {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  return isOne(value, { records, kinds }) ? value : null;
}

export function isOne<One extends AnyRecord>(value: unknown, { records, kinds }: OneOf<One>): value is One {
  return isRecord(value, kinds, records);
}

export function readFields(text: string): Readonly<Record<string, unknown>> {
  return fieldsOf(JSON.parse(text));
}

export function fieldsOf(value: unknown): Readonly<Record<string, unknown>> {
  return typeof value === "object" && value !== null ? { ...value } : {};
}

function isRecord(value: unknown, kinds: readonly string[], records: Records): boolean {
  const { kind, ...given } = fieldsOf(value);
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
