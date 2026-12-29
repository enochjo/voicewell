import type { AccountShown, SignedOut, SignIn, SignInMark } from "../wire/front_desk_asks";
import {
  accountAnswers,
  accountFirstTold,
  accountHandlers,
  accountTold,
  askingAccount,
  type SignInAnswers,
} from "./account";
import { askingLater } from "./effect";
import {
  type Answered,
  type AnswerTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type Asked,
  answerIn,
  asking,
  isAskedOf,
} from "./front_desk";
import { googleFailed, googleOfferedAgain } from "./google";
import type { SignInHappening } from "./happening";
import { type Kept, keeping } from "./kept";
import { type Beginning, changes, type StepTo, standing, stays } from "./machine";
import { fellSilent, silenceAfter } from "./patience";
import { checkingNobody, openedChecking, type SignInAt, type SignInState, signedOutAs, signingInWith } from "./sign_in";
import { mayComeLateWhile, onlyHappensWhile, type SignInHandler, type SignInHandlers, stepOf } from "./step";

const awaitingSilence = silenceAfter(0, { kind: "sign_in_unanswered" });

export const checking = (kept: Kept): Beginning<SignInState> =>
  openedChecking(kept, [askingAccount(kept.signIn), awaitingSilence]);

type Unanswered = SignInAt<"checking" | "checking_nobody" | "signing_in">;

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
      return signIn.told.sign_in;
    case "checking_nobody":
    case "signed_out":
    case "signing_in":
      return null;
  }
}

const firstTold = <Each extends Unanswered>(
  signIn: Each,
  answer: AccountShown | null,
  asked: Asked<"see_account" | "sign_in">,
): StepTo<Each | SignInAt<"signed_in">> =>
  answer === null ? stays(signIn, [askingLater(asked, ASKED_AGAIN_AFTER_SECONDS)]) : accountFirstTold(signIn, answer);

const afterSignIn: SignInHandler<readonly [answer: AccountShown | null]> = onlyHappensWhile({
  checking: (signIn, answer) => firstTold(signIn, answer, { kind: "see_account", sign_in: signIn.mark }),
  checking_nobody: (signIn, answer) => firstTold(signIn, answer, { kind: "see_account", sign_in: null }),
  signing_in: (signIn, answer) => firstTold(signIn, answer, signIn.asked),
  signed_in: (signIn, answer) => (answer === null ? stays(signIn, []) : accountTold(signIn, answer)),
});

const ANSWERS: SignInAnswers<"see_account" | "sign_in" | keyof typeof accountAnswers> = {
  ...accountAnswers,
  see_account: afterSignIn,
  sign_in: afterSignIn,
};

const signedOutBy = (signIn: SignInState, told: SignedOut): StepTo<SignInAt<"signed_out">> =>
  signedOutAs(signIn, told, [keeping({ signIn: null })]);

const afterSignedOut: SignInHandler<readonly [answer: SignedOut]> = onlyHappensWhile({
  checking: signedOutBy,
  checking_nobody: signedOutBy,
  signing_in: signedOutBy,
  signed_in: signedOutBy,
  signed_out: signedOutBy,
});

export function signInAnswered(signIn: SignInState, { asked, text }: Answered): StepTo<SignInState> {
  if (markOn(asked) !== markHeld(signIn)) {
    return stays(signIn, []);
  }
  const signedOut = answerIn("sign_out", text);
  if (signedOut !== null) {
    return stepOf(afterSignedOut, signIn, signedOut);
  }
  return isAskedOf(ANSWERS, asked) ? answeredTo(asked.kind, signIn, text) : stays(signIn, []);
}

function answeredTo<Name extends keyof typeof ANSWERS>(
  name: Name,
  signIn: SignInState,
  text: string | null,
): StepTo<SignInState> {
  const answer = answerIn(name, text);
  return answer === null || isSignedIn<Name>(answer) ? stepOf(ANSWERS[name], signIn, answer) : stays(signIn, []);
}

function isSignedIn<Name extends keyof typeof ANSWERS>(
  answer: AnswerTo<Name>,
): answer is Exclude<AnswerTo<Name>, SignedOut> {
  switch (answer.kind) {
    case "signed_out":
      return false;
    case "account_shown":
    case "checkout_opened":
    case "end_session_first":
    case "group_made":
      return true;
  }
}

export const signInHandlers: SignInHandlers<SignInHappening> = {
  ...accountHandlers,
  sign_in_unanswered: mayComeLateWhile({
    checking: (signIn) => changes(signIn, { patience: fellSilent(signIn.patience) }, []),
    checking_nobody: (signIn) => changes(signIn, { patience: fellSilent(signIn.patience) }, []),
    signing_in: (signIn) => changes(signIn, { patience: fellSilent(signIn.patience) }, []),
  }),
  google_button_failed: onlyHappensWhile({
    signed_out: (signIn) => changes(signIn, { googleButton: googleFailed(signIn.googleButton) }, []),
  }),
  google_again_tapped: onlyHappensWhile({
    signed_out: (signIn) =>
      changes(signIn, { googleButton: googleOfferedAgain(standing(signIn.googleButton, "failed")) }, []),
  }),
  google_signed_in: onlyHappensWhile({
    signed_out: (signIn, { idToken }) => {
      const asked: SignIn = { kind: "sign_in", google_id_token: idToken };
      return signingInWith(signIn, asked, [asking(asked), awaitingSilence]);
    },
  }),
  sign_out_tapped: onlyHappensWhile({
    signed_in: (signIn) =>
      checkingNobody(signIn, [
        keeping({ signIn: null }),
        asking({ kind: "sign_out", sign_in: signIn.told.sign_in }),
        askingAccount(null),
        awaitingSilence,
      ]),
  }),
};
