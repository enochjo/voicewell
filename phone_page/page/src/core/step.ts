import type { ByKind } from "../wire/read";
import type { Effect } from "./effect";
import type { AnswerTo, AskName, Replied } from "./front_desk";
import type { Due } from "./happening";
import { type LeadsOf, type State, type StateOf, type StepTo, standing, stays } from "./machine";
import type { Place, PlaceLeadsTo } from "./place";
import type { SignInLeadsTo, SignInState } from "./sign_in";

type HandledAt<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> = {
  readonly [Kind in Each["kind"]]?: (
    state: Extract<Each, { readonly kind: Kind }>,
    ...told: Told
  ) => StepTo<Extract<Each, { readonly kind: Kind | Leads[Kind] }>>;
};

type Elsewhere<Each extends State, Told extends readonly unknown[]> = (state: Each, ...told: Told) => readonly Effect[];

interface OnlyThere<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> {
  readonly at: HandledAt<Each, Leads, Told>;
  readonly elsewhere: null;
}

interface PerhapsLate<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> {
  readonly at: HandledAt<Each, Leads, Told>;
  readonly elsewhere: Elsewhere<Each, Told>;
}

type OnlyThereOrLate<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> =
  | OnlyThere<Each, Leads, Told>
  | PerhapsLate<Each, Leads, Told>;

const COMES_LATE = {
  link_copied: "a phone copies when it can, and the link may have left the page by then",
  link_not_copied: "a phone may refuse only after the link has left the page",
  link_not_shared: "a phone's share sheet stays open for as long as a person looks at it",
} as const;

type MayComeLate = Due["kind"] | keyof typeof COMES_LATE;

type HandlerOf<
  Kind,
  Each extends State,
  Leads extends LeadsOf<Each>,
  Told extends readonly unknown[],
> = Kind extends MayComeLate ? OnlyThereOrLate<Each, Leads, Told> : OnlyThere<Each, Leads, Told>;

export type AtPlaces<Told extends readonly unknown[]> = HandledAt<Place, PlaceLeadsTo, Told>;

export type PlaceHandler<Told extends readonly unknown[]> = OnlyThereOrLate<Place, PlaceLeadsTo, Told>;

export type Handlers<Each extends State> = {
  readonly [Kind in keyof ByKind<Each>]: HandlerOf<
    Kind,
    Place,
    PlaceLeadsTo,
    readonly [happening: ByKind<Each>[Kind], signIn: SignInState]
  >;
};

export type PlaceAnswers<Name extends AskName> = {
  readonly [Each in Name]: PlaceHandler<readonly [answer: AnswerTo<Each> | null, to: Replied<Each>]>;
};

export type SignInHandler<Told extends readonly unknown[]> = OnlyThereOrLate<SignInState, SignInLeadsTo, Told>;

export type SignInTapped<Told extends readonly unknown[]> = OnlyThere<SignInState, SignInLeadsTo, Told>;

export type SignInHandlers<Each extends State> = {
  readonly [Kind in keyof ByKind<Each>]: HandlerOf<
    Kind,
    SignInState,
    SignInLeadsTo,
    readonly [happening: ByKind<Each>[Kind]]
  >;
};

function handling<Each extends State, Leads extends LeadsOf<Each>>() {
  return {
    onlyHappensAt: <Told extends readonly unknown[]>(
      at: HandledAt<Each, Leads, Told>,
    ): OnlyThere<Each, Leads, Told> => ({ at, elsewhere: null }),
    mayComeLate: <Told extends readonly unknown[]>(
      at: HandledAt<Each, Leads, Told>,
    ): PerhapsLate<Each, Leads, Told> => ({ at, elsewhere: () => [] }),
    mayComeLateAndStill: <Told extends readonly unknown[]>(
      elsewhere: Elsewhere<Each, Told>,
      at: HandledAt<Each, Leads, Told>,
    ): PerhapsLate<Each, Leads, Told> => ({ at, elsewhere }),
  };
}

export const { onlyHappensAt, mayComeLate, mayComeLateAndStill } = handling<Place, PlaceLeadsTo>();

export const { onlyHappensAt: onlyHappensWhile, mayComeLate: mayComeLateWhile } = handling<
  SignInState,
  SignInLeadsTo
>();

export function stepOf<Each extends StateOf<State>, Leads extends LeadsOf<Each>, Told extends readonly unknown[]>(
  { at, elsewhere }: OnlyThereOrLate<Each, Leads, Told>,
  state: Each,
  ...told: Told
): StepTo<Each> {
  const kind: Each["kind"] = state.kind;
  const step = at[kind]?.(standing(state, kind), ...told);
  if (step !== undefined) {
    return step;
  }
  if (elsewhere === null) {
    throw new Error(`This happens only at ${Object.keys(at).join(" or ")}, but the page is at ${kind}`);
  }
  return stays(state, elsewhere(state, ...told));
}
