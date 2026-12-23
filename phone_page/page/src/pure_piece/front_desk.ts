// The one way the page asks the Front desk anything, and hears its answer.
import {
  account,
  becomeAMember,
  buy,
  deleteAccount,
  endStart,
  groups,
  makeGroup,
  readBecomeAMemberAnswer,
  readBuyAnswer,
  readEndStartAnswer,
  readGroupsAnswer,
  readMakeGroupAnswer,
  readReceiptAnswer,
  readRefundOrDeleteAnswer,
  readSessionStart,
  readSignInState,
  readStartProgress,
  refund,
  sessionReceipt,
  signIn,
  signOut,
  startProgress,
  startSession,
} from "../world/phone_link";

/** How long the Front desk, or a session, has to answer, in seconds, before the page takes it as unreached. Guessed. */
export const ANSWERED_WITHIN = 15;

// The same for an ask that takes it long, renting a GPU or paying back a card. Given up on too soon, its person would tap
// again. Guessed.
const ANSWERED_SLOWLY_WITHIN = 120;

// What the page's sign-in asks, then what its place does.
const SIGN_IN_ASKS = {
  account: { ...account, read: readSignInState, within: ANSWERED_WITHIN },
  sign_in: { ...signIn, read: readSignInState, within: ANSWERED_WITHIN },
  sign_out: { ...signOut, read: readSignInState, within: ANSWERED_WITHIN },
  groups: { ...groups, read: readGroupsAnswer, within: ANSWERED_WITHIN },
  make_group: { ...makeGroup, read: readMakeGroupAnswer, within: ANSWERED_WITHIN },
  buy: { ...buy, read: readBuyAnswer, within: ANSWERED_WITHIN },
  refund: { ...refund, read: readRefundOrDeleteAnswer, within: ANSWERED_SLOWLY_WITHIN },
  delete_account: { ...deleteAccount, read: readRefundOrDeleteAnswer, within: ANSWERED_SLOWLY_WITHIN },
};
const PLACE_ASKS = {
  start_session: { ...startSession, read: readSessionStart, within: ANSWERED_SLOWLY_WITHIN },
  start_progress: { ...startProgress, read: readStartProgress, within: ANSWERED_WITHIN },
  end_start: { ...endStart, read: readEndStartAnswer, within: ANSWERED_WITHIN },
  session_receipt: { ...sessionReceipt, read: readReceiptAnswer, within: ANSWERED_WITHIN },
  become_a_member: { ...becomeAMember, read: readBecomeAMemberAnswer, within: ANSWERED_WITHIN },
};

/** @public Every ask of the Front desk by name, to be answered `within` so many seconds. */
export const ASKS = { ...SIGN_IN_ASKS, ...PLACE_ASKS };

/** What the page's sign-in asks of the Front desk, by name. */
export type SignInAsk = keyof typeof SIGN_IN_ASKS;

/** What its place asks of it. */
export type PlaceAsk = keyof typeof PLACE_ASKS;

/** @public Each ask, with what the Front desk may answer it. */
export type Answers = { readonly [Name in keyof typeof ASKS]: NonNullable<ReturnType<(typeof ASKS)[Name]["read"]>> };

type Headers = Readonly<Record<string, string>>;

/** @public Ask the Front desk in `after` seconds. Its answer, or that none came in time, comes back as Answered. */
export interface AskEffect<Name extends keyof Answers = keyof Answers> {
  readonly kind: "ask_front_desk";
  readonly ask: Name;
  readonly headers: Headers;
  readonly after: number;
}

/** @public The Front desk's answer to `ask`, made with `headers`, when the page's own clock read `at`. A null `text` is no
 * answer. */
export interface Answered<Name extends keyof Answers = keyof Answers> {
  readonly kind: "front_desk_answered";
  readonly ask: Name;
  readonly headers: Headers;
  readonly text: string | null;
  readonly at: number;
}

export function asking<Name extends keyof Answers>(ask: Name, headers: Headers, after = 0): AskEffect<Name> {
  return { kind: "ask_front_desk", ask, headers, after };
}

/** What a part of the page does on the answer to each ask, from what it `Held`. One it can't read, such as an error page, is
 * null, as none is. */
export type AnswerHandlers<Name extends keyof Answers, Held, Takes> = {
  readonly [Each in Name]: (
    held: Held,
    answer: Answers[Each] | null,
    asked: { readonly headers: Headers; readonly at: number },
  ) => Takes;
};

/** The step `handlers` take from `held` on what the Front desk `answered`. Null for an ask they don't answer. */
export function onAnswer<Name extends keyof Answers, Held, Takes>(
  handlers: AnswerHandlers<Name, Held, Takes>,
  held: Held,
  { ask, text, headers, at }: Answered,
): Takes | null {
  if (!isOf(handlers, ask)) {
    return null;
  }
  const answer = text === null ? null : ((ASKS[ask].read(text) as Answers[Name] | undefined) ?? null);
  return handlers[ask](held, answer, { headers, at });
}

const isOf = <Name extends string>(handlers: Readonly<Record<Name, unknown>>, name: string): name is Name =>
  name in handlers;

/** How long the page waits, in seconds, before asking the Front desk again what it is waiting on. Guessed. */
export const ASKED_AGAIN_AFTER = 2;

/** How long the Front desk is silent, in seconds, before the page says it can't be reached. Guessed. */
export const SILENT_AFTER = 3;

/** What the page says of an ask that got no answer. */
export const unreached = "Voicewell couldn't be reached. Please try again.";

/** What it says while it asks again by itself. */
export const stillUnreached = "Voicewell can't be reached. Trying again.";
