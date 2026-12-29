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

interface AllOf<Held> {
  readonly held: Held;
}

type TypeOfOne<Held> =
  AllOf<Held> extends AllOf<number>
    ? "number" | "whole_number"
    : AllOf<Held> extends AllOf<boolean>
      ? "yes_or_no"
      : AllOf<Held> extends AllOf<string>
        ? TypeOfText<Held>
        : AllOf<Held> extends AllOf<readonly unknown[]>
          ? { readonly list: TypeOf<EachOf<Held>> }
          : { readonly records: readonly KindOf<Held>[] };

type TypeOfText<Held> = string extends Held
  ? "text"
  : AllOf<Held> extends AllOf<Named<string, string>>
    ? "text"
    : { readonly words: readonly Held[] };

type EachOf<Held> = Held extends readonly (infer Each)[] ? Each : never;

type KindOf<Held> = Held extends AnyRecord ? Held["kind"] : never;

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
  } catch (failure) {
    if (!(failure instanceof SyntaxError)) {
      throw failure;
    }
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
