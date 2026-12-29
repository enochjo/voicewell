import type { ByKind } from "../wire/read";
import { type Arrived, AUDIO_PATH, type FromPhone, type TappedToRecord, TEXT_PATH } from "../wire/session_messages";
import type { AnswerTo, AskEffect, AskName, Replied } from "./front_desk";
import type { Connection, Due } from "./happening";
import type { KeepEffect } from "./kept";
import { type LeadsOf, type State, standing } from "./machine";
import type { Place, PlaceLeadsTo } from "./place";
import type { SignInLeadsTo, SignInState } from "./sign_in";

const STEPPED: unique symbol = Symbol("only core/step.ts sets this");

export interface Stepped<Each> extends StepTo<Each> {
  readonly [STEPPED]: "by its table";
}

export interface StepTo<Each> {
  readonly to: Each;
  readonly effects: readonly Effect[];
}

type HandledAt<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> = {
  readonly [Kind in Each["kind"]]?: (
    state: Extract<Each, { readonly kind: Kind }>,
    ...told: Told
  ) => StepTo<Extract<Each, { readonly kind: Leads[Kind] }>>;
};

interface Handler<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]> {
  readonly at: HandledAt<Each, Leads, Told>;
  readonly elsewhere: ((state: Each, ...told: Told) => readonly Effect[]) | null;
}

export type AtPlaces<Told extends readonly unknown[]> = HandledAt<Place, PlaceLeadsTo, Told>;

export type PlaceHandler<Told extends readonly unknown[]> = Handler<Place, PlaceLeadsTo, Told>;

export type Handlers<Each extends State> = {
  readonly [Kind in keyof ByKind<Each>]: PlaceHandler<readonly [happening: ByKind<Each>[Kind], signIn: SignInState]>;
};

export type PlaceAnswers<Name extends AskName> = {
  readonly [Each in Name]: PlaceHandler<readonly [answer: AnswerTo<Each> | null, to: Replied<Each>]>;
};

export type SignInHandler<Told extends readonly unknown[]> = Handler<SignInState, SignInLeadsTo, Told>;

export type SignInHandlers<Each extends State> = {
  readonly [Kind in keyof ByKind<Each>]: SignInHandler<readonly [happening: ByKind<Each>[Kind]]>;
};

function handling<Each extends State, Leads extends LeadsOf<Each>>() {
  return {
    onlyHappensAt: <Told extends readonly unknown[]>(at: HandledAt<Each, Leads, Told>): Handler<Each, Leads, Told> => ({
      at,
      elsewhere: null,
    }),
    mayComeLate: <Told extends readonly unknown[]>(at: HandledAt<Each, Leads, Told>): Handler<Each, Leads, Told> => ({
      at,
      elsewhere: () => [],
    }),
    mayComeLateAndStill: <Told extends readonly unknown[]>(
      elsewhere: (state: Each, ...told: Told) => readonly Effect[],
      at: HandledAt<Each, Leads, Told>,
    ): Handler<Each, Leads, Told> => ({ at, elsewhere }),
  };
}

export const { onlyHappensAt, mayComeLate, mayComeLateAndStill } = handling<Place, PlaceLeadsTo>();

export const { onlyHappensAt: onlyHappensWhile, mayComeLate: mayComeLateWhile } = handling<
  SignInState,
  SignInLeadsTo
>();

export function stepOf<Each extends State, Leads extends LeadsOf<Each>, Told extends readonly unknown[]>(
  { at, elsewhere }: Handler<Each, Leads, Told>,
  state: Each,
  ...told: Told
): Stepped<Each> {
  const kind: Each["kind"] = state.kind;
  const step = at[kind]?.(standing(state, kind), ...told);
  if (step !== undefined) {
    return stepped(step);
  }
  if (elsewhere === null) {
    throw new Error(`This happens only at ${Object.keys(at).join(" or ")}, but the page is at ${kind}`);
  }
  return stepped({ to: state, effects: elsewhere(state, ...told) });
}

export const stays = <Each extends State>(state: Each): Stepped<Each> => stepped({ to: state, effects: [] });

const stepped = <Each>({ to, effects }: StepTo<Each>): Stepped<Each> => ({ to, effects, [STEPPED]: "by its table" });

export type Effect =
  | AskEffect
  | { readonly kind: "later"; readonly seconds: number; readonly happening: Due }
  | KeepEffect
  | { readonly kind: "leave_invite" }
  | { readonly kind: "begin_checkout" }
  | { readonly kind: "open_checkout"; readonly address: string }
  | { readonly kind: "close_checkout" }
  | {
      readonly kind: "connect";
      readonly connection: "text";
      readonly address: string;
      readonly first: Arrived;
    }
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: TappedToRecord }
  | { readonly kind: "tell_session"; readonly connection: "text"; readonly message: FromPhone }
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer }
  | { readonly kind: "let_go"; readonly connection: Connection }
  | { readonly kind: "copy"; readonly text: string }
  | { readonly kind: "share"; readonly link: string };

export function connectionAddress(connection: Connection, sessionAddress: string): string {
  const address = new URL({ text: TEXT_PATH, audio: AUDIO_PATH }[connection], sessionAddress);
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}
