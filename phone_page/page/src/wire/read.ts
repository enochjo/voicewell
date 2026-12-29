declare const NAMED: unique symbol;

export type Named<Plain extends number | string, Name extends string> = Plain & { readonly [NAMED]: Name };

type FieldType =
  | "text"
  | "number"
  | "whole_number"
  | "yes_or_no"
  | { readonly words: readonly string[] }
  | { readonly records: readonly string[] }
  | { readonly list: FieldType }
  | { readonly orNone: FieldType };

export type Records = Readonly<Record<string, Readonly<Record<string, FieldType>>>>;

interface AnyRecord {
  readonly kind: string;
}

type Without<Held, Left> = Held extends Left ? never : Held;

type TypeOf<Held> = null extends Held ? { readonly orNone: TypeOfOne<Without<Held, null>> } : TypeOfOne<Held>;

type TypeOfOne<Held> = [Held] extends [number]
  ? "number" | "whole_number"
  : [Held] extends [boolean]
    ? "yes_or_no"
    : [Held] extends [string]
      ? string extends Held
        ? "text"
        : TypeOfWords<Held>
      : [Held] extends [readonly (infer Each)[]]
        ? { readonly list: TypeOf<Each> }
        : [Held] extends [AnyRecord]
          ? { readonly records: readonly Held["kind"][] }
          : never;

type TypeOfWords<Word extends string> = [Word] extends [Named<string, string>]
  ? "text"
  : { readonly words: readonly Word[] };

type Inside<Held> = Held extends readonly (infer Each)[]
  ? Inside<Each>
  : Held extends AnyRecord
    ? Held | { readonly [Field in keyof Held]: Inside<Held[Field]> }[keyof Held]
    : never;

type RecordsOf<One extends AnyRecord> = {
  readonly [Each in Inside<One> as Each["kind"]]: {
    readonly [Field in Exclude<keyof Each, "kind">]: TypeOf<Each[Field]>;
  };
};

export type ByKind<Each extends AnyRecord> = { readonly [One in Each as One["kind"]]: One };

export interface OneOf<One extends AnyRecord> {
  readonly is: (value: unknown) => value is One;
}

export type OneIn<Expected> = Expected extends OneOf<infer One> ? One : never;

export function oneOf<One extends AnyRecord>(
  records: Records & RecordsOf<One>,
  kinds: readonly One["kind"][],
): OneOf<One> {
  return { is: (value): value is One => isRecord(value, kinds, records) };
}

export function read<One extends AnyRecord>(text: string, { is }: OneOf<One>): One | null {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  return is(value) ? value : null;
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

function allHold(type: FieldType, values: readonly unknown[], records: Records): boolean {
  return values.every((one) => holds(type, one, records));
}

function holds(type: FieldType, value: unknown, records: Records): boolean {
  switch (type) {
    case "text":
      return typeof value === "string";
    case "number":
      return Number.isFinite(value);
    case "whole_number":
      return Number.isInteger(value);
    case "yes_or_no":
      return typeof value === "boolean";
  }
  if ("orNone" in type) {
    return value === null || holds(type.orNone, value, records);
  }
  if ("list" in type) {
    return Array.isArray(value) && allHold(type.list, value, records);
  }
  if ("words" in type) {
    return typeof value === "string" && type.words.includes(value);
  }
  return isRecord(value, type.records, records);
}
