import { asks } from "../wire/front_desk_asks";
import { type OneIn, type OneOf, read } from "../wire/read";

export type AskName = keyof typeof asks;

type AskedBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["asked"]> & { readonly kind: Name } };

type AnswersBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["answers"]> };

export type Asked<Name extends AskName = AskName> = AskedBy[Name];

export type AnswerTo<Name extends AskName> = AnswersBy[Name];

const readAs: { readonly [Name in AskName]: { readonly answers: OneOf<AnswerTo<Name>> } } = asks;

export const ANSWERED_WITHIN_SECONDS = 15;

export interface AskEffect {
  readonly kind: "ask_front_desk";
  readonly asked: Asked;
  readonly after: number;
}

export interface AnsweredTo<Name extends AskName = AskName> {
  readonly asked: Asked<Name>;
  readonly askedAt: number;
  readonly at: number;
}

export interface Answered extends AnsweredTo {
  readonly kind: "front_desk_answered";
  readonly text: string | null;
}

export const asking = (asked: Asked): AskEffect => askingLater(asked, 0);

export function askingLater(asked: Asked, after: number): AskEffect {
  return { kind: "ask_front_desk", asked, after };
}

export type AnswerHandlers<Name extends AskName, Held, Takes, Handled = never> = {
  readonly [Each in Name]: (held: Held, answer: Exclude<AnswerTo<Each>, Handled> | null, to: AnsweredTo<Each>) => Takes;
};

interface Answering<Name extends AskName, Held, Takes, Handled extends AnswerTo<AskName>> {
  readonly handlers: AnswerHandlers<Name, Held, Takes, Handled>;
  readonly handled: readonly Handled["kind"][];
}

export function answerIn<Name extends AskName>(name: Name, text: string | null): AnswerTo<Name> | null {
  return text === null ? null : read(text, readAs[name].answers);
}

export function onAnswer<Name extends AskName, Held, Takes, Handled extends AnswerTo<AskName>>(
  { handlers, handled }: Answering<Name, Held, Takes, Handled>,
  held: Held,
  { asked, text, askedAt, at }: Answered,
): Takes | null {
  if (!isAskedOf(handlers, asked)) {
    return null;
  }
  const name: Name = asked.kind;
  const answer = answerIn(name, text);
  return answer === null || isLeft(answer, handled) ? handlers[name](held, answer, { asked, askedAt, at }) : null;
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

export const ASKED_AGAIN_AFTER_SECONDS = 2;

export const SILENT_AFTER_SECONDS = 3;

export const UNREACHED = "Voicewell couldn't be reached. Please try again.";

export const STILL_UNREACHED = "Voicewell can't be reached. Trying again.";

export type AskFailed = "hosting" | "unreached";

export function whyFailed(failed: AskFailed | null): string | null {
  switch (failed) {
    case null:
      return null;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return UNREACHED;
  }
}
