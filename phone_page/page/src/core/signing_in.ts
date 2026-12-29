import type { AccountShown, SignedOut, SignInMark } from "../wire/front_desk_asks";
import { accountAnswers, accountHandlers, accountTold, askingAccount, type SignInAnswers } from "./account";
import {
  type Answered,
  type AnswerTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type Asked,
  type AskName,
  answerIn,
  asking,
  askingLater,
  isAskedOf,
  SILENT_AFTER_SECONDS,
} from "./front_desk";
import type { SignInHappening } from "./happening";
import { type Kept, keeping } from "./kept";
import type { Beginning } from "./machine";
import {
  checkingNobody,
  type LeadsSignInTo,
  openedChecking,
  type SignInAt,
  type SignInState,
  signedOutAs,
  signingInWith,
} from "./sign_in";
import {
  type Effect,
  mayComeLateWhile,
  onlyHappensWhile,
  type SignInHandler,
  type SignInHandlers,
  type Stepped,
  type StepTo,
  stays,
  stepOf,
} from "./step";

const awaitingSilence: Effect = {
  kind: "later",
  seconds: SILENT_AFTER_SECONDS,
  happening: { kind: "sign_in_unanswered" },
};

export function checking({
  signIn: mark,
  lastStart,
}: Pick<Kept, "signIn" | "lastStart">): StepTo<Beginning<SignInState>> {
  return { to: openedChecking(mark, lastStart?.group ?? null), effects: [askingAccount(mark), awaitingSilence] };
}

function askingToSignIn(idToken: string): Effect {
  return asking({ kind: "sign_in", google_id_token: idToken });
}

function markOn(asked: Asked): SignInMark | null {
  switch (asked.kind) {
    case "see_account":
    case "sign_out":
    case "make_group":
    case "become_a_member":
    case "say_whose_voice":
    case "delete_voice":
    case "remove_member":
    case "buy":
    case "refund":
    case "delete_account":
    case "start_session":
      return asked.sign_in;
    case "sign_in":
    case "follow_start":
    case "end_or_cancel":
    case "see_receipt":
      return null;
  }
}

function markHeld(signIn: SignInState): SignInMark | null {
  switch (signIn.kind) {
    case "checking":
      return signIn.mark;
    case "signed_in":
      return signIn.sign_in;
    case "signed_out":
    case "signing_in":
      return null;
  }
}

const afterSignIn: SignInHandler<readonly [answer: AccountShown | null]> = onlyHappensWhile({
  checking: (signIn, answer) =>
    answer === null
      ? {
          to: signIn,
          effects: [askingLater({ kind: "see_account", sign_in: signIn.mark }, ASKED_AGAIN_AFTER_SECONDS)],
        }
      : accountTold(signIn, answer),
  signing_in: (signIn, answer) =>
    answer === null
      ? {
          to: signIn,
          effects: [askingLater({ kind: "sign_in", google_id_token: signIn.idToken }, ASKED_AGAIN_AFTER_SECONDS)],
        }
      : accountTold(signIn, answer),
  signed_in: (signIn, answer) => (answer === null ? { to: signIn, effects: [] } : accountTold(signIn, answer)),
});

const ANSWERS: SignInAnswers<"see_account" | "sign_in" | keyof typeof accountAnswers> = {
  ...accountAnswers,
  see_account: afterSignIn,
  sign_in: afterSignIn,
};

const isBuying = ({ kind }: Asked): boolean => kind === "buy";

const signedOutBy = (
  signIn: LeadsSignInTo<"signed_out">,
  { google_client_id }: SignedOut,
  asked: Asked,
): StepTo<SignInAt<"signed_out">> => ({
  to: signedOutAs(signIn, google_client_id),
  effects: [keeping({ signIn: null }), ...(isBuying(asked) ? [{ kind: "close_checkout" } as const] : [])],
});

const afterSignedOut: SignInHandler<readonly [answer: SignedOut, asked: Asked]> = onlyHappensWhile({
  checking: signedOutBy,
  signing_in: signedOutBy,
  signed_in: signedOutBy,
  signed_out: signedOutBy,
});

export function signInAnswered(signIn: SignInState, { asked, text }: Answered): Stepped<SignInState> {
  if (markOn(asked) !== markHeld(signIn)) {
    return stays(signIn);
  }
  const answer = answerIn(asked.kind, text);
  if (answer !== null && !isSignedIn(answer)) {
    return stepOf(afterSignedOut, signIn, answer, asked);
  }
  return isAskedOf(ANSWERS, asked) ? answeredTo(asked.kind, signIn, text) : stays(signIn);
}

function answeredTo<Name extends keyof typeof ANSWERS>(
  name: Name,
  signIn: SignInState,
  text: string | null,
): Stepped<SignInState> {
  const answer = answerIn(name, text);
  return answer === null || isSignedIn<Name>(answer) ? stepOf(ANSWERS[name], signIn, answer) : stays(signIn);
}

function isSignedIn<Name extends AskName>(answer: AnswerTo<Name>): answer is Exclude<AnswerTo<Name>, SignedOut> {
  return answer.kind !== "signed_out";
}

export const signInHandlers: SignInHandlers<SignInHappening> = {
  ...accountHandlers,
  sign_in_unanswered: mayComeLateWhile({
    checking: (signIn) => ({ to: { ...signIn, silent: true }, effects: [] }),
    signing_in: (signIn) => ({ to: { ...signIn, silent: true }, effects: [] }),
  }),
  google_button_failed: onlyHappensWhile({
    signed_out: (signIn) => ({ to: { ...signIn, googleButton: "failed" }, effects: [] }),
  }),
  google_again_tapped: onlyHappensWhile({
    signed_out: (signIn) => ({ to: { ...signIn, googleButton: "offered" }, effects: [] }),
  }),
  google_signed_in: onlyHappensWhile({
    signed_out: (signIn, { idToken }) => ({
      to: signingInWith(signIn, idToken),
      effects: [askingToSignIn(idToken), awaitingSilence],
    }),
  }),
  sign_out_tapped: onlyHappensWhile({
    signed_in: (signIn) => ({
      to: checkingNobody(signIn),
      effects: [
        keeping({ signIn: null }),
        asking({ kind: "sign_out", sign_in: signIn.sign_in }),
        askingAccount(null),
        awaitingSilence,
      ],
    }),
  }),
};
