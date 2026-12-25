import { asks } from "../world/front_desk_asks";
import { type OneIn, type OneOf, read } from "../world/read";

export type AskName = keyof typeof asks;

type AskedBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["asked"]> & { readonly kind: Name } };

type AnswersBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["answers"]> };

export type Asked<Name extends AskName = AskName> = AskedBy[Name];

export type AnswerTo<Name extends AskName> = AnswersBy[Name];

const readAs: { readonly [Name in AskName]: { readonly answers: OneOf<AnswerTo<Name>> } } = asks;

export const ANSWERED_WITHIN = 15;

export interface AskEffect {
  readonly kind: "ask_front_desk";
  readonly asked: Asked;
  readonly after: number;
}

export interface Answered {
  readonly kind: "front_desk_answered";
  readonly asked: Asked;
  readonly text: string | null;
  readonly at: number;
}

export function asking(asked: Asked, after = 0): AskEffect {
  return { kind: "ask_front_desk", asked, after };
}

export type AnswerHandlers<Name extends AskName, Held, Takes, Handled = never> = {
  readonly [Each in Name]: (
    held: Held,
    answer: Exclude<AnswerTo<Each>, Handled> | null,
    asked: Asked<Each>,
    at: number,
  ) => Takes;
};

export function answerIn<Name extends AskName>(name: Name, text: string | null): AnswerTo<Name> | null {
  return text === null ? null : read(text, readAs[name].answers);
}

export function onAnswer<Name extends AskName, Held, Takes, Handled extends AnswerTo<AskName>>(
  handlers: AnswerHandlers<Name, Held, Takes, Handled>,
  held: Held,
  { asked, text, at }: Answered,
  handled: readonly Handled["kind"][],
): Takes | null {
  if (!isAskedOf(handlers, asked)) {
    return null;
  }
  const name: Name = asked.kind;
  const answer = answerIn(name, text);
  return answer === null || isLeft(answer, handled) ? handlers[name](held, answer, asked, at) : null;
}

function isAskedOf<Name extends AskName>(
  handlers: Readonly<Record<Name, unknown>>,
  asked: Asked,
): asked is Asked<Name> {
  return asked.kind in handlers;
}

function isLeft<Answer extends AnswerTo<AskName>, Handled extends AnswerTo<AskName>>(
  answer: Answer,
  handled: readonly Handled["kind"][],
): answer is Exclude<Answer, Handled> {
  return !handled.includes(answer.kind);
}

export const ASKED_AGAIN_AFTER = 2;

export const SILENT_AFTER = 3;

export const unreached = "Voicewell couldn't be reached. Please try again.";

export const stillUnreached = "Voicewell can't be reached. Trying again.";
