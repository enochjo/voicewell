import type { ByKind } from "../wire/read";

const STANDS_AS: unique symbol = Symbol("only core/machine.ts sets this");

const BEGINS: unique symbol = Symbol("only core/machine.ts opens this");

export interface State {
  readonly kind: string;
}

interface StandsAs<Kind> {
  readonly [STANDS_AS]: Kind;
}

export type StateOf<Each extends State> = Each extends State ? Each & StandsAs<Each["kind"]> : never;

export type LeadsOf<Each extends State> = { readonly [Kind in Each["kind"]]: Each["kind"] };

interface Whole<Kinds> {
  readonly kinds: Kinds;
}

export type Into<Leads, To> = {
  readonly [From in keyof Leads]: Whole<To> extends Whole<Leads[From]> ? From : never;
}[keyof Leads];

type Written<Each extends State, To extends Each["kind"]> = { readonly kind: To } & ByKind<Each>[To];

type Reached<Each extends State, To extends Each["kind"]> = ByKind<Each>[To] & StandsAs<To>;

export interface Beginning<Each> {
  readonly [BEGINS]: Each;
}

interface Machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"]> {
  readonly begins: <To extends Begins>(to: Written<Each, To>) => Beginning<Reached<Each, To>>;
  readonly goes: <To extends Each["kind"]>(from: StandsAs<Into<Leads, To>>, to: Written<Each, To>) => Reached<Each, To>;
}

export function machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"]>(): Machine<
  Each,
  Leads,
  Begins
> {
  const stands = <To extends Each["kind"]>(to: Written<Each, To>): Reached<Each, To> => ({
    ...to,
    [STANDS_AS]: to.kind,
  });
  return { begins: (to) => ({ [BEGINS]: stands(to) }), goes: (_, to) => stands(to) };
}

export function begun<Each>(beginning: Beginning<Each>): Each {
  return beginning[BEGINS];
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
