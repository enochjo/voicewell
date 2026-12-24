// The one way the page asks the Front desk anything, and hears its answer.
import { asks } from "../world/front_desk_asks";
import { type OneIn, type OneOf, read } from "../world/read";

/** @public Every ask of the Front desk, by the kind of the record it carries. */
export type AskName = keyof typeof asks;

/** @public What the ask `Name` carries. */
export type Asked<Name extends AskName = AskName> = OneIn<(typeof asks)[Name]["asked"]>;

/** @public What the Front desk may answer it. */
export type AnswerTo<Name extends AskName> = OneIn<(typeof asks)[Name]["answers"]>;

/** @public How long the Front desk, or a session, has to answer, in seconds, before the page takes it as unreached. Guessed. */
export const ANSWERED_WITHIN = 15;

/** @public Ask the Front desk in `after` seconds. Its answer, or that none came in time, comes back as Answered. */
export interface AskEffect {
  readonly kind: "ask_front_desk";
  readonly asked: Asked;
  readonly after: number;
}

/** @public The Front desk's answer to `asked`, when the page's own clock read `at`. A null `text` is no answer. */
export interface Answered {
  readonly kind: "front_desk_answered";
  readonly asked: Asked;
  readonly text: string | null;
  readonly at: number;
}

export function asking(asked: Asked, after = 0): AskEffect {
  return { kind: "ask_front_desk", asked, after };
}

/** What a part of the page does on the answer to each ask, from what it `Held`, but on an answer that is `Handled` before.
 * No answer is null. */
export type AnswerHandlers<Name extends AskName, Held, Takes, Handled = never> = {
  readonly [Each in Name]: (
    held: Held,
    answer: Exclude<AnswerTo<Each>, Handled> | null,
    asked: Asked<Each>,
    at: number,
  ) => Takes;
};

/** What the Front desk answered. An answer the page can't read, such as an error page, is null, as none is. */
export function answerIn({ asked, text }: Answered): AnswerTo<AskName> | null {
  return text === null ? null : read(text, asks[asked.kind].answers as OneOf<AnswerTo<AskName>>);
}

/** The step `handlers` take from `held` on what the Front desk `answered`. Null for an ask they don't answer. */
export function onAnswer<Name extends AskName, Held, Takes, Handled>(
  handlers: AnswerHandlers<Name, Held, Takes, Handled>,
  held: Held,
  answered: Answered,
): Takes | null {
  const { asked, at } = answered;
  if (!(asked.kind in handlers)) {
    return null;
  }
  type AnyHandler = (held: Held, answer: AnswerTo<AskName> | null, asked: Asked, at: number) => Takes;
  // biome-ignore lint/plugin/forced_types: a handler is found by the name of the ask it is given
  return (handlers as unknown as Record<AskName, AnyHandler>)[asked.kind](held, answerIn(answered), asked, at);
}

/** How long the page waits, in seconds, before asking the Front desk again what it is waiting on. Guessed. */
export const ASKED_AGAIN_AFTER = 2;

/** How long the Front desk is silent, in seconds, before the page says it can't be reached. Guessed. */
export const SILENT_AFTER = 3;

/** What the page says of an ask that got no answer. */
export const unreached = "Voicewell couldn't be reached. Please try again.";

/** What it says while it asks again by itself. */
export const stillUnreached = "Voicewell can't be reached. Trying again.";
