import { asks } from "../wire/front_desk_asks";
import type { HostKey } from "../wire/keys";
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

export interface Answered<Name extends AskName = AskName> extends AnsweredTo<Name> {
  readonly kind: "front_desk_answered";
  readonly text: string | null;
}

export const asking = (asked: Asked): AskEffect => askingLater(asked, 0);

export function askingLater(asked: Asked, after: number): AskEffect {
  return { kind: "ask_front_desk", asked, after };
}

export function askingToEnd(hostKey: HostKey): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export function answerIn<Name extends AskName>(name: Name, text: string | null): AnswerTo<Name> | null {
  return text === null ? null : read(text, readAs[name].answers);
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
