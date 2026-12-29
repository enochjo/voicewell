import { asks, type HostKey, type PageKey, type SignInMark } from "../wire/front_desk_asks";
import { type OneIn, type OneOf, read } from "../wire/read";

export type AskName = keyof typeof asks;

type AskedBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["asked"]> & { readonly kind: Name } };

type AnswersBy = { readonly [Name in AskName]: OneIn<(typeof asks)[Name]["answers"]> };

export type Asked<Name extends AskName = AskName> = AskedBy[Name];

export type AnswerTo<Name extends AskName> = AnswersBy[Name];

const readAs: { readonly [Name in AskName]: { readonly answers: OneOf<AnswerTo<Name>> } } = asks;

export const ANSWERED_WITHIN_SECONDS = 15;

export type SafeToRepeat = "end_or_cancel" | "follow_start" | "see_account" | "see_receipt" | "sign_in" | "sign_out";

export type AskedOnce = Exclude<AskName, SafeToRepeat>;

export interface Asks<Name extends AskName> {
  readonly kind: "ask_front_desk";
  readonly asked: Asked<Name>;
}

export type AskEffect = Asks<AskName>;

export interface Answered {
  readonly kind: "front_desk_answered";
  readonly asked: Asked;
  readonly text: string | null;
  readonly at: number;
}

export const asking = <Name extends AskName>(asked: Asked<Name> & { readonly kind: Name }): Asks<Name> => ({
  kind: "ask_front_desk",
  asked,
});

export interface Replied<Name extends AskName> {
  readonly asked: Asked<Name>;
  readonly at: number;
}

export function answerIn<Name extends AskName>(name: Name, text: string | null): AnswerTo<Name> | null {
  return text === null ? null : read(text, readAs[name].answers);
}

export function isAskedOf<Name extends AskName>(
  handlers: Readonly<Record<Name, unknown>>,
  asked: Asked,
): asked is Asked<Name> {
  return asked.kind in handlers;
}

export function hostKeyMade(made: string): HostKey {
  const asked = { kind: "end_or_cancel", host_key: made };
  if (!asks.end_or_cancel.asked.is(asked)) {
    throw new Error("The Front desk doesn't take this as a Host key");
  }
  return asked.host_key;
}

export function hostsKey({ key, hosting }: { readonly key: PageKey; readonly hosting: boolean }): HostKey {
  const asked = { kind: "see_receipt", host_key: key };
  if (!(hosting && asks.see_receipt.asked.is(asked))) {
    throw new Error("Only a session's Host has a Host key");
  }
  return asked.host_key;
}

export function pageKeyIn(key: unknown): PageKey | null {
  const asked = { kind: "follow_start", key };
  return asks.follow_start.asked.is(asked) ? asked.key : null;
}

export function signInMarkIn(mark: unknown): SignInMark | null {
  const asked = { kind: "sign_out", sign_in: mark };
  return asks.sign_out.asked.is(asked) ? asked.sign_in : null;
}

export function isSentAsThePageCloses({ kind }: Asked): boolean {
  switch (kind) {
    case "end_or_cancel":
      return true;
    case "become_a_member":
    case "buy":
    case "delete_account":
    case "delete_voice":
    case "follow_start":
    case "make_group":
    case "refund":
    case "remove_member":
    case "say_whose_voice":
    case "see_account":
    case "see_receipt":
    case "sign_in":
    case "sign_out":
    case "start_session":
      return false;
  }
}

export const ASKED_AGAIN_AFTER_SECONDS = 2;

export const SILENT_AFTER_SECONDS = 3;

export const UNREACHED = "Voicewell couldn't be reached. Please try again.";

export const STILL_UNREACHED = "Voicewell can't be reached. Trying again.";
