// The page's sign-in: asking whether it is signed in, signing in with Google, and signing out.
import { googleIdTokenHeader, type SignInState, signInHeader } from "../world/phone_link";
import {
  type Account,
  type AccountHappening,
  accountAnswers,
  accountHandlers,
  accountTold,
  askingAccount,
} from "./account";
import {
  type Answered,
  type AnswerHandlers,
  ASKED_AGAIN_AFTER,
  asking,
  onAnswer,
  SILENT_AFTER,
  type SignInAsk,
} from "./front_desk";
import type { GroupShown } from "./place";
import type { Effect } from "./step";

/**
 * The page's sign-in, kept apart from the place it shows. Checking or signing in, it is `silent` once the Front desk has
 * been so for long enough to say it can't be reached.
 */
export type SignIn =
  // Asking whether the page is signed in with the mark it keeps, null for none, and holding the Group last started for.
  | {
      readonly kind: "checking";
      readonly mark: string | null;
      readonly group: GroupShown | null;
      readonly silent: boolean;
    }
  | { readonly kind: "signed_out"; readonly googleClientId: string }
  // Google has signed the person in, and the page asks the Front desk to.
  | { readonly kind: "signing_in"; readonly idToken: string; readonly silent: boolean }
  | ({ readonly kind: "signed_in" } & Account);

/** Something that happened to the page's sign-in. */
export type SignInHappening =
  | Answered
  // The time has come to say so if the Front desk has yet to answer.
  | { readonly kind: "sign_in_unanswered" }
  // Google's button signed the person in, giving `idToken` for the Front desk.
  | { readonly kind: "google_signed_in"; readonly idToken: string }
  | { readonly kind: "sign_out_tapped" }
  | AccountHappening;

/** The page's sign-in next, and what the page does for it, in this order. */
export interface SignInStep {
  readonly signIn: SignIn;
  readonly effects: readonly Effect[];
}

/** What a part of the sign-in does on each of the happenings `Each`. */
export type SignInHandlers<Each extends { readonly kind: string }> = {
  readonly [Kind in Each["kind"]]: (signIn: SignIn, happening: Extract<Each, { readonly kind: Kind }>) => SignInStep;
};

const awaitingSilence: Effect = {
  kind: "later",
  seconds: SILENT_AFTER,
  happening: { kind: "sign_in_unanswered" },
};

/** The page asks whether it is signed in with the sign-in mark it keeps, having last started for `group`, each null for none. */
export function checking(mark: string | null, group: GroupShown | null): SignInStep {
  return {
    signIn: { kind: "checking", mark, group, silent: false },
    effects: [askingAccount(mark), awaitingSilence],
  };
}

function askingToSignIn(idToken: string, after = 0): Effect {
  return asking("sign_in", { [googleIdTokenHeader]: idToken }, after);
}

function markHeld(signIn: SignIn): string | null {
  return signIn.kind === "checking" || signIn.kind === "signed_in" ? signIn.mark : null;
}

// What the page does on the answer to each ask.
const ANSWERS: AnswerHandlers<SignInAsk, SignIn, SignInStep> = {
  ...accountAnswers,
  account: afterSignIn,
  sign_in: afterSignIn,
  // The page holds that sign-in no more.
  sign_out: (signIn) => unchanged(signIn),
};

function afterSignIn(signIn: SignIn, answer: SignInState | null): SignInStep {
  if (answer !== null) {
    return accountTold(signIn, answer);
  }
  switch (signIn.kind) {
    case "checking":
      return { signIn, effects: [askingAccount(signIn.mark, ASKED_AGAIN_AFTER)] };
    case "signing_in":
      return { signIn, effects: [askingToSignIn(signIn.idToken, ASKED_AGAIN_AFTER)] };
    // Its Credits and Receipts stay as last shown.
    case "signed_in":
      return unchanged(signIn);
    case "signed_out":
      throw new Error(`The page's sign-in got no answer while ${signIn.kind}`);
  }
}

/** What the page's sign-in does on each happening. One that can't come then, such as Google's answer while signed in, throws. */
export const signInHandlers: SignInHandlers<SignInHappening> = {
  ...accountHandlers,
  // An answer about a sign-in the page no longer holds, as it asked before signing out, changes nothing.
  front_desk_answered: (signIn, answered) =>
    ((answered.headers[signInHeader] ?? null) === markHeld(signIn) ? onAnswer(ANSWERS, signIn, answered) : null) ??
    unchanged(signIn),
  sign_in_unanswered: (signIn) =>
    signIn.kind === "checking" || signIn.kind === "signing_in"
      ? { signIn: { ...signIn, silent: true }, effects: [] }
      : unchanged(signIn),
  google_signed_in: (signIn, { idToken }) => {
    if (signIn.kind !== "signed_out") {
      throw new Error(`Google signed the page in while ${signIn.kind}`);
    }
    return {
      signIn: { kind: "signing_in", idToken, silent: false },
      effects: [askingToSignIn(idToken), awaitingSilence],
    };
  },
  // Signed out at once, whether or not the Front desk can be reached.
  sign_out_tapped: (signIn) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person signed out while ${signIn.kind}`);
    }
    const again = checking(null, null);
    const signingOut = asking("sign_out", { [signInHeader]: signIn.mark });
    return { signIn: again.signIn, effects: [{ kind: "keep_sign_in", mark: null }, signingOut, ...again.effects] };
  },
};

function unchanged(signIn: SignIn): SignInStep {
  return { signIn, effects: [] };
}
