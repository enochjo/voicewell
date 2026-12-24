// The page's sign-in: asking whether it is signed in, signing in with Google, and signing out.
import type { AccountShown, Group, SignedOut } from "../world/front_desk_asks";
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
  type AskName,
  answerIn,
  asking,
  onAnswer,
  SILENT_AFTER,
} from "./front_desk";
import { type Kept, keeping } from "./kept";
import type { Effect } from "./step";

/**
 * The page's sign-in, kept apart from the place it shows. Checking or signing in, it is `silent` once the Front desk has
 * been so for long enough to say it can't be reached. Signed in to no Account yet, it holds the `group` last started for.
 */
export type SignIn =
  // Asking whether the page is signed in with the mark it keeps, null for none.
  | {
      readonly kind: "checking";
      readonly mark: string | null;
      readonly group: Group | null;
      readonly silent: boolean;
    }
  | { readonly kind: "signed_out"; readonly googleClientId: string; readonly group: Group | null }
  // Google has signed the person in, and the page asks the Front desk to.
  | {
      readonly kind: "signing_in";
      readonly idToken: string;
      readonly group: Group | null;
      readonly silent: boolean;
    }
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

/** What a part of the sign-in does on the answer to each ask. That no one is signed in is handled before, once for all. */
export type SignInAnswers<Name extends AskName> = AnswerHandlers<Name, SignIn, SignInStep, SignedOut>;

const awaitingSilence: Effect = {
  kind: "later",
  seconds: SILENT_AFTER,
  happening: { kind: "sign_in_unanswered" },
};

/** The page asks whether it is signed in as the browser `kept`. */
export function checking({ signIn: mark, lastStart }: Pick<Kept, "signIn" | "lastStart">): SignInStep {
  return {
    signIn: { kind: "checking", mark, group: lastStart?.group ?? null, silent: false },
    effects: [askingAccount(mark), awaitingSilence],
  };
}

function askingToSignIn(idToken: string, after = 0): Effect {
  return asking({ kind: "sign_in", google_id_token: idToken }, after);
}

function markHeld(signIn: SignIn): string | null {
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

// What the page does on the answer to each ask.
const ANSWERS: SignInAnswers<"see_account" | "sign_in" | keyof typeof accountAnswers> = {
  ...accountAnswers,
  see_account: afterSignIn,
  sign_in: afterSignIn,
};

function afterSignIn(signIn: SignIn, answer: AccountShown | null): SignInStep {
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
  front_desk_answered: (signIn, answered) => {
    const { asked } = answered;
    // An answer about a sign-in the page no longer holds, as it asked before signing out, changes nothing.
    if (("sign_in" in asked ? asked.sign_in : null) !== markHeld(signIn)) {
      return unchanged(signIn);
    }
    const answer = answerIn(answered);
    // Any ask of someone signed in may find they no longer are, as when they deleted their Account on another phone.
    if (answer?.kind === "signed_out") {
      return {
        signIn: { kind: "signed_out", googleClientId: answer.google_client_id, group: signIn.group },
        effects: [keeping({ signIn: null }), ...(asked.kind === "buy" ? [{ kind: "close_checkout" } as const] : [])],
      };
    }
    return onAnswer(ANSWERS, signIn, answered) ?? unchanged(signIn);
  },
  sign_in_unanswered: (signIn) =>
    signIn.kind === "checking" || signIn.kind === "signing_in"
      ? { signIn: { ...signIn, silent: true }, effects: [] }
      : unchanged(signIn),
  google_signed_in: (signIn, { idToken }) => {
    if (signIn.kind !== "signed_out") {
      throw new Error(`Google signed the page in while ${signIn.kind}`);
    }
    return {
      signIn: { kind: "signing_in", idToken, group: signIn.group, silent: false },
      effects: [askingToSignIn(idToken), awaitingSilence],
    };
  },
  // Signed out at once, whether or not the Front desk can be reached.
  sign_out_tapped: (signIn) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person signed out while ${signIn.kind}`);
    }
    const again = checking({ signIn: null, lastStart: null });
    const signingOut = asking({ kind: "sign_out", sign_in: signIn.sign_in });
    return { signIn: again.signIn, effects: [keeping({ signIn: null }), signingOut, ...again.effects] };
  },
};

function unchanged(signIn: SignIn): SignInStep {
  return { signIn, effects: [] };
}
