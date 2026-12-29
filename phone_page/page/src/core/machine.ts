import type { ByKind } from "../wire/read";
import {
  type Effect,
  type EffectAtAnyTime,
  type EffectOnEntering,
  effectOf,
  type HeldOpen,
  lettingGo,
  type Opening,
  type Telling,
} from "./effect";
import type { AskedOnce, Asks } from "./front_desk";

const STANDS_AS: unique symbol = Symbol("only core/machine.ts sets this");

const OF: unique symbol = Symbol("only the types ask for this");

const HOLDS: unique symbol = Symbol("only core/machine.ts sets this");

const MADE: unique symbol = Symbol("only core/machine.ts opens this");

export interface State {
  readonly kind: string;
}

interface Table<Stands, Leads, Does> {
  readonly stands: Stands;
  readonly leads: Leads;
  readonly does: Does;
}

interface StandsAs<Kind, Own> {
  readonly [STANDS_AS]: Kind;
  readonly [OF]: Own;
}

type Part = StandsAs<string, unknown>;

export type StateAny = State & Part;

interface AnyPart extends Part, State {
  readonly [HOLDS]: HeldOpen | null;
}

export interface AsksFor<Name extends AskedOnce> {
  readonly asks: Name;
}

export interface Opens<Held extends HeldOpen> {
  readonly holds: Held;
}

export interface HoldsOpen<Held extends HeldOpen> extends Opens<Held> {
  readonly tells: Held;
}

type NothingDone = Readonly<Record<never, never>>;

type StandingAs<Each extends State, Own> = Each extends State ? Each & StandsAs<Each["kind"], Own> : never;

export type StateOf<Each extends State, Leads, Does = NothingDone> = StandingAs<Each, Table<Each, Leads, Does>>;

export type LeadsOf<Each extends State> = { readonly [Kind in Each["kind"]]: Exclude<Each["kind"], Kind> };

interface Whole<Held> {
  readonly held: Held;
}

type Into<Leads, To> = {
  readonly [From in keyof Leads]: From extends To ? never : Whole<To> extends Whole<Leads[From]> ? From : never;
}[keyof Leads];

type Having<Does, Named extends string> = {
  readonly [Kind in keyof Does]: Does[Kind] extends Readonly<Record<Named, unknown>> ? Kind : never;
}[keyof Does];

type At<Does, Kind, Named extends string> = Kind extends keyof Does
  ? Extract<Does[Kind], Readonly<Record<Named, unknown>>>[Named]
  : never;

type Lone<Kinds> = readonly [Kinds];

type OpenedInto<Does, From, To> =
  Lone<At<Does, To, "holds">> extends Lone<never>
    ? readonly []
    : Lone<From> extends Lone<Having<Does, "holds">>
      ? readonly []
      : readonly [Opening<At<Does, To, "holds">>];

type AskedAt<Does, To> = To extends keyof Does
  ? Does[To] extends AsksFor<infer Name>
    ? readonly [Asks<Name>]
    : readonly []
  : readonly [];

type ToldWhile<Does, Kinds> =
  Lone<Kinds> extends Lone<Having<Does, "tells">> ? Telling<At<Does, Kinds, "tells">> : never;

type EffectsInto<Does, From, To> = readonly [
  ...OpenedInto<Does, From, To>,
  ...AskedAt<Does, To>,
  ...(EffectOnEntering | ToldWhile<Does, From> | ToldWhile<Does, To>)[],
];

type ToldBy<Each> =
  Whole<Each> extends Whole<StandsAs<infer Kind, Table<unknown, unknown, infer Does>>> ? ToldWhile<Does, Kind> : never;

type EffectsAt<Each> = readonly (EffectAtAnyTime | ToldBy<Each>)[];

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

type Unchanging = "kind" | typeof STANDS_AS | typeof OF;

type Changes<Fields> = Partial<MovedIn<Omit<Fields, Unchanging>> & Readonly<Record<Unchanging, never>>>;

type Reached<Each extends State, Kind extends Each["kind"], Own> = { readonly kind: Kind } & ByKind<Each>[Kind] &
  StandsAs<Kind, Own>;

interface Machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"], Does> {
  readonly begins: <To extends Begins>(
    to: { readonly kind: To } & BegunIn<ByKind<Each>[To]>,
    effects: EffectsInto<Does, "nothing before", To>,
  ) => Beginning<Reached<Each, To, Table<Each, Leads, Does>>>;
  readonly goes: <To extends Each["kind"], From extends StandsAs<Into<Leads, To>, Table<Each, Leads, Does>>>(
    from: From,
    to: { readonly kind: To } & CarriedIn<From, ByKind<Each>[To]>,
    effects: EffectsInto<Does, From[typeof STANDS_AS], To>,
  ) => StepTo<Reached<Each, To, Table<Each, Leads, Does>>>;
}

type HeldAt<Does> = { readonly [Kind in Having<Does, "holds">]: At<Does, Kind, "holds"> };

type HeldOrNone<Does> = Whole<Having<Does, "holds">> extends Whole<never> ? null : HeldAt<Does>;

export function machine<
  Each extends State,
  Leads extends LeadsOf<Each>,
  Begins extends Each["kind"],
  Does extends Partial<Readonly<Record<Each["kind"], unknown>>> = NothingDone,
>(held: HeldOrNone<Does>): Machine<Each, Leads, Begins, Does> {
  const holding = (kind: Each["kind"]): HeldOpen | null =>
    Object.entries<HeldOpen>({ ...held }).find(([each]) => each === kind)?.[1] ?? null;
  const reached = <To extends Each["kind"]>(kind: To, fields: object): Reached<Each, To, Table<Each, Leads, Does>> => {
    const state = { ...fields, kind, [HOLDS]: holding(kind), [STANDS_AS]: kind };
    const isIt = (made: { readonly kind: To }): made is Reached<Each, To, Table<Each, Leads, Does>> =>
      made.kind === kind;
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

export function changes<Each extends StateAny>(
  from: Each,
  change: Changes<Each>,
  effects: EffectsAt<Each>,
): StepTo<Each> {
  const put = putTogether({ from, to: { ...from, ...change }, effects });
  return { [MADE]: { effects: put.effects, to: { ...from, ...put.to }, how: "moved" } };
}

export function stays<Each extends StateAny>(state: Each, effects: EffectsAt<Each>): StepTo<Each> {
  return { [MADE]: { to: state, effects: effects.map(effectOf), how: "moved" } };
}

export function stillDoes<Each>(
  { [MADE]: { to, effects } }: StepTo<Each>,
  elsewhere: readonly EffectOnEntering[],
): StepTo<Each> {
  return { [MADE]: { to, effects: [...effects, ...elsewhere.map(effectOf)], how: "moved" } };
}

export function taken<Each>({ [MADE]: { to, effects } }: StepTo<Each> | Beginning<Each>): Taken<Each> {
  return { to, effects };
}

type GivenEffect = Parameters<typeof effectOf>[0];

type Loose = Readonly<Record<string, unknown>>;

interface Putting {
  readonly from: object;
  readonly to: object;
  readonly effects: readonly GivenEffect[];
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
      ...effects.map(effectOf),
      ...Object.values(given).flatMap((each) => (isMade(each) ? each[MADE].effects : [])),
      ...left.flatMap(([, was]) => gone(was)),
    ],
  };
}

const outOf = (given: unknown): unknown => (isMade(given) ? given[MADE].to : given);

const heldBy = (part: unknown): HeldOpen | null => (isPart(part) ? part[HOLDS] : null);

function leaving({ from, next }: { readonly from: object; readonly next: object }): readonly Effect[] {
  const held = heldBy(from);
  return held === null || held === heldBy(next) ? [] : [lettingGo(held)];
}

function gone(was: unknown): readonly Effect[] {
  const held = heldBy(was);
  const inside = isPart(was) ? putTogether({ from: was, to: {}, effects: [] }).effects : [];
  return held === null ? inside : [lettingGo(held), ...inside];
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
