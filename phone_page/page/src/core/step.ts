import type { ByKind } from "../wire/read";
import type { EffectOnEntering } from "./effect";
import type { AnswerTo, AskName, Asks, Replied } from "./front_desk";
import type { Due } from "./happening";
import { type LeadsOf, type State, type StateAny, type StepTo, standing, stays, stillDoes } from "./machine";
import type { Place, PlaceLeadsTo } from "./place";
import type { SignInLeadsTo, SignInState } from "./sign_in";

type HandledAt<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> = {
  readonly [Kind in Each["kind"]]?: (
    state: Extract<Each, { readonly kind: Kind }>,
    ...told: Told
  ) => StepTo<Extract<Each, { readonly kind: Kind | Leads[Kind] }>>;
};

type Does = readonly EffectOnEntering[];

interface OnlyThere<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> {
  readonly at: HandledAt<Each, Leads, Told>;
  readonly late: null;
}

type IsFor<Each extends State, Told extends readonly unknown[]> = (state: Each, ...told: Told) => boolean;

interface Late<Checks, Each extends State, Told extends readonly unknown[], Done extends Does> {
  readonly isFor: Checks;
  readonly elsewhere: (state: Each, ...told: Told) => Done;
}

interface PerhapsLate<
  Each extends State,
  Leads extends LeadsOf<Each>,
  Told extends readonly unknown[],
  Done extends Does = Does,
  Checks extends IsFor<Each, Told> | null = IsFor<Each, Told> | null,
> {
  readonly at: HandledAt<Each, Leads, Told>;
  readonly late: Late<Checks, Each, Told, Done>;
}

type ForItsOwn<
  Each extends State,
  Leads extends LeadsOf<Each>,
  Told extends readonly unknown[],
  Done extends Does = Does,
> = PerhapsLate<Each, Leads, Told, Done, IsFor<Each, Told>>;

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

type AnswerTold<Name extends AskName> = readonly [answer: AnswerTo<Name> | null, to: Replied<Name>];

export type AllAnswers<Name extends AskName> = { readonly [Each in Name]: PlaceHandler<AnswerTold<Each>> };

export type UndoneAnswers = Readonly<
  Record<"start_session", ForItsOwn<Place, PlaceLeadsTo, AnswerTold<"start_session">, readonly [Asks<"end_or_cancel">]>>
>;

type ForWhicheverPage = "end_or_cancel" | "make_group";

export type PlaceAnswers<Name extends Exclude<AskName, keyof UndoneAnswers>> = {
  readonly [Each in Name]: Each extends ForWhicheverPage
    ? PlaceHandler<AnswerTold<Each>>
    : ForItsOwn<Place, PlaceLeadsTo, AnswerTold<Each>>;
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

const nothing = () => [];

function handling<Each extends State, Leads extends LeadsOf<Each>>() {
  return {
    onlyHappensAt: <Told extends readonly unknown[]>(
      at: HandledAt<Each, Leads, Told>,
    ): OnlyThere<Each, Leads, Told> => ({ at, late: null }),
    mayComeLate: <Told extends readonly unknown[]>(
      at: HandledAt<Each, Leads, Told>,
    ): PerhapsLate<Each, Leads, Told> => ({ at, late: { isFor: null, elsewhere: nothing } }),
    mayComeLateFor: <Told extends readonly unknown[]>(
      isFor: IsFor<Each, Told>,
      at: HandledAt<Each, Leads, Told>,
    ): ForItsOwn<Each, Leads, Told> => ({ at, late: { isFor, elsewhere: nothing } }),
    mayComeLateAndStill: <Told extends readonly unknown[]>(
      elsewhere: Late<null, Each, Told, Does>["elsewhere"],
      at: HandledAt<Each, Leads, Told>,
    ): PerhapsLate<Each, Leads, Told> => ({ at, late: { isFor: null, elsewhere } }),
    undoneWhenLate: <Told extends readonly unknown[], Done extends Does>(
      late: ForItsOwn<Each, Leads, Told, Done>["late"],
      at: HandledAt<Each, Leads, Told>,
    ): ForItsOwn<Each, Leads, Told, Done> => ({ at, late }),
  };
}

export const { onlyHappensAt, mayComeLate, mayComeLateAndStill, mayComeLateFor, undoneWhenLate } = handling<
  Place,
  PlaceLeadsTo
>();

export const { onlyHappensAt: onlyHappensWhile, mayComeLate: mayComeLateWhile } = handling<
  SignInState,
  SignInLeadsTo
>();

export function stepOf<Each extends StateAny, Leads extends LeadsOf<Each>, Told extends readonly unknown[]>(
  { at, late }: OnlyThereOrLate<Each, Leads, Told>,
  state: Each,
  ...told: Told
): StepTo<Each> {
  const kind: Each["kind"] = state.kind;
  const step = late?.isFor?.(state, ...told) === false ? undefined : at[kind]?.(standing(state, kind), ...told);
  if (step !== undefined) {
    return step;
  }
  if (late === null) {
    throw new Error(`This happens only at ${Object.keys(at).join(" or ")}, but the page is at ${kind}`);
  }
  return stillDoes(stays(state, []), late.elsewhere(state, ...told));
}
