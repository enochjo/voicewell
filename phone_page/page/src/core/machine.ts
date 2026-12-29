import type { ByKind } from "../wire/read";

const STANDS_AS: unique symbol = Symbol("only core/machine.ts sets this");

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

interface Machine<Each extends State, Leads extends LeadsOf<Each>, Begins extends Each["kind"]> {
  readonly begins: <To extends Begins>(to: Written<Each, To>) => Reached<Each, To>;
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
  return { begins: stands, goes: (_, to) => stands(to) };
}

export function standing<Each extends State, Kind extends Each["kind"]>(
  state: Each,
  kind: Kind,
): Extract<Each, { readonly kind: Kind }> {
  if (!isAt(state, kind)) {
    throw new Error(`This happens only at ${kind}, but the page is at ${state.kind}`);
  }
  return state;
}

function isAt<Each extends State, Kind extends Each["kind"]>(
  state: Each,
  kind: Kind,
): state is Extract<Each, { readonly kind: Kind }> {
  return state.kind === kind;
}
