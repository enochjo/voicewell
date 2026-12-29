import type { ByKind } from "../wire/read";
import type { Effect } from "./effect";

const STANDS_AS: unique symbol = Symbol("only core/machine.ts sets this");

const ONCE_LEFT: unique symbol = Symbol("only core/machine.ts sets this");

const MADE: unique symbol = Symbol("only core/machine.ts opens this");

export interface State {
  readonly kind: string;
}

interface StandsAs<Kind> {
  readonly [STANDS_AS]: Kind;
}

type Part = StandsAs<string>;

interface AnyPart extends Part, State {
  readonly [ONCE_LEFT]: readonly Effect[];
}

export type StateOf<Each extends State> = Each extends State ? Each & StandsAs<Each["kind"]> : never;

export type LeadsOf<Each extends State> = { readonly [Kind in Each["kind"]]: Exclude<Each["kind"], Kind> };

interface Whole<Held> {
  readonly held: Held;
}

type Into<Leads, To> = {
  readonly [From in keyof Leads]: From extends To ? never : Whole<To> extends Whole<Leads[From]> ? From : never;
}[keyof Leads];

export interface Taken<Each> {
  readonly to: Each;
  readonly effects: readonly Effect[];
}

interface Made<Each, How extends "begun" | "moved"> {
  readonly [MADE]: Taken<Each> & { readonly how: How };
}

export type StepTo<Each> = Made<Each, "moved">;

export type Beginning<Each> = Made<Each, "begun">;

type PartIn<Held> = Extract<Held, Part>;

type PartsAs<Held, Given> = Whole<PartIn<Held>> extends Whole<never> ? Held : Exclude<Held, Part> | Given;

type BegunIn<Fields> = { readonly [Name in keyof Fields]: PartsAs<Fields[Name], Beginning<PartIn<Fields[Name]>>> };

type HasField<From, Name> = From extends unknown ? (Name extends keyof From ? true : false) : never;

type CarriedIn<From, Fields> = {
  readonly [Name in keyof Fields]: PartsAs<
    Fields[Name],
    true extends HasField<From, Name>
      ? PartIn<Fields[Name]> | StepTo<PartIn<Fields[Name]>>
      : Beginning<PartIn<Fields[Name]>>
  >;
};

type NeverUntold<Held> = Whole<PartIn<Held>> extends Whole<never> ? Exclude<Held, null> : Held;

type MovedIn<Fields> = {
  readonly [Name in keyof Fields]: PartsAs<NeverUntold<Fields[Name]>, StepTo<PartIn<Fields[Name]>>>;
};

type Unchanging = "kind" | typeof STANDS_AS;

type Changes<Fields> = Partial<MovedIn<Omit<Fields, Unchanging>> & Readonly<Record<Unchanging, never>>>;

type Reached<Each extends State, Kind extends Each["kind"]> = { readonly kind: Kind } & ByKind<Each>[Kind] &
  StandsAs<Kind>;

interface Machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"]> {
  readonly begins: <To extends Begins>(
    to: { readonly kind: To } & BegunIn<ByKind<Each>[To]>,
    effects: readonly Effect[],
  ) => Beginning<Reached<Each, To>>;
  readonly goes: <To extends Each["kind"], From extends StandsAs<Into<Leads, To>>>(
    from: From,
    to: { readonly kind: To } & CarriedIn<From, ByKind<Each>[To]>,
    effects: readonly Effect[],
  ) => StepTo<Reached<Each, To>>;
}

type OnceLeft<Kind extends string> = Readonly<Record<Kind, readonly Effect[]>>;

export function machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"]>(
  onceLeft: OnceLeft<Each["kind"]> | null,
): Machine<Each, Leads, Begins> {
  const reached = <To extends Each["kind"]>(kind: To, fields: object): Reached<Each, To> => {
    const state = { ...fields, kind, [ONCE_LEFT]: onceLeft === null ? [] : onceLeft[kind], [STANDS_AS]: kind };
    const isIt = (made: { readonly kind: To }): made is Reached<Each, To> => made.kind === kind;
    if (!isIt(state)) {
      throw new Error(`Core made a state that isn't ${kind}`);
    }
    return state;
  };
  return {
    begins: (to, effects) => {
      const put = putTogether({ from: {}, to, effects });
      return { [MADE]: { to: reached(to.kind, put.to), effects: put.effects, how: "begun" } };
    },
    goes: (from, to, effects) => {
      const put = putTogether({ from, to, effects });
      const next = reached(to.kind, put.to);
      return { [MADE]: { to: next, effects: [...put.effects, ...leaving({ from, next })], how: "moved" } };
    },
  };
}

export function changes<Each extends State & Part>(
  from: Each,
  change: Changes<Each>,
  effects: readonly Effect[],
): StepTo<Each> {
  const put = putTogether({ from, to: { ...from, ...change }, effects });
  return { [MADE]: { effects: put.effects, to: { ...from, ...put.to }, how: "moved" } };
}

export function stays<Each extends State & Part>(state: Each, effects: readonly Effect[]): StepTo<Each> {
  return { [MADE]: { to: state, effects, how: "moved" } };
}

export function taken<Each>({ [MADE]: { to, effects } }: StepTo<Each> | Beginning<Each>): Taken<Each> {
  return { to, effects };
}

type Standing<Kind extends string> = { readonly kind: Kind } & StandsAs<Kind>;

export type OneOpen<Row extends string> = Standing<Row | "shut">;

export const openIn = <Row extends string>({ kind }: OneOpen<Row>): Row | null => (kind === "shut" ? null : kind);

const openAt = <Kind extends string>(kind: Kind): Standing<Kind> & AnyPart => ({
  kind,
  [ONCE_LEFT]: [],
  [STANDS_AS]: kind,
});

export const opened = <Row extends string>(_: OneOpen<Row>, row: Row): StepTo<Standing<Row>> => ({
  [MADE]: { to: openAt(row), effects: [], how: "moved" },
});

export const shut = (_: Part): StepTo<Standing<"shut">> => ({
  [MADE]: { to: openAt("shut"), effects: [], how: "moved" },
});

export const shutAtFirst: Beginning<Standing<"shut">> = {
  [MADE]: { to: openAt("shut"), effects: [], how: "begun" },
};

type Loose = Readonly<Record<string, unknown>>;

interface Putting {
  readonly from: object;
  readonly to: object;
  readonly effects: readonly Effect[];
}

function putTogether({ from, to, effects }: Putting): Taken<Loose> {
  const given: Loose = { ...to };
  const left = Object.entries<unknown>({ ...from }).filter(([name, was]) => {
    const now = given[name];
    return !(now === was || isMade(now));
  });
  return {
    to: Object.fromEntries(Object.entries(given).map(([name, now]) => [name, outOf(now)])),
    effects: [
      ...effects,
      ...Object.values(given).flatMap((each) => (isMade(each) ? each[MADE].effects : [])),
      ...left.flatMap(([, was]) => gone(was)),
    ],
  };
}

const outOf = (given: unknown): unknown => (isMade(given) ? given[MADE].to : given);

function leaving({ from, next }: { readonly from: object; readonly next: object }): readonly Effect[] {
  const still = isPart(next) ? next[ONCE_LEFT] : [];
  return isPart(from) ? from[ONCE_LEFT].filter((effect) => !still.includes(effect)) : [];
}

function gone(was: unknown): readonly Effect[] {
  return isPart(was) ? [...was[ONCE_LEFT], ...Object.values<unknown>({ ...was }).flatMap(gone)] : [];
}

function isMade(value: unknown): value is Made<unknown, "begun" | "moved"> {
  return typeof value === "object" && value !== null && MADE in value;
}

function isPart(value: unknown): value is AnyPart {
  return typeof value === "object" && value !== null && STANDS_AS in value;
}

export function standing<Each extends State, Kind extends Each["kind"]>(
  state: Each | null,
  ...kinds: readonly Kind[]
): Extract<Each, { readonly kind: Kind }> {
  if (state === null || !isAt(state, kinds)) {
    throw new Error(`This happens only at ${kinds.join(" or ")}, but the page is at ${state?.kind ?? "none"}`);
  }
  return state;
}

function isAt<Each extends State, Kind extends Each["kind"]>(
  state: Each,
  kinds: readonly Kind[],
): state is Extract<Each, { readonly kind: Kind }> {
  return kinds.some((kind) => kind === state.kind);
}
