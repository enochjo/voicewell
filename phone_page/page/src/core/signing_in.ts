import type { AccountShown } from "../wire/front_desk_asks";
import { accountAnswers, accountHandlers, accountTold, askingAccount } from "./account";
import { ASKED_AGAIN_AFTER_SECONDS, answerIn, asking, askingLater, onAnswer, SILENT_AFTER_SECONDS } from "./front_desk";
import type { SignInHappening } from "./happening";
import { type Kept, keeping } from "./kept";
import type { SignInState } from "./sign_in";
import type { Effect, SignInAnswers, SignInHandlers, SignInStep } from "./step";

const awaitingSilence: Effect = {
  kind: "later",
  seconds: SILENT_AFTER_SECONDS,
  happening: { kind: "sign_in_unanswered" },
};

export function checking({ signIn: mark, lastStart }: Pick<Kept, "signIn" | "lastStart">): SignInStep {
  return {
    signIn: {
      kind: "checking",
      mark,
      group: lastStart?.group ?? null,
      speechModels: lastStart?.speechModels ?? null,
      silent: false,
    },
    effects: [askingAccount(mark), awaitingSilence],
  };
}

function askingToSignIn(idToken: string): Effect {
  return asking({ kind: "sign_in", google_id_token: idToken });
}

function markHeld(signIn: SignInState): string | null {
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

const ANSWERS: SignInAnswers<"see_account" | "sign_in" | keyof typeof accountAnswers> = {
  ...accountAnswers,
  see_account: afterSignIn,
  sign_in: afterSignIn,
};

function afterSignIn(signIn: SignInState, answer: AccountShown | null): SignInStep {
  if (answer !== null) {
    return accountTold(signIn, answer);
  }
  switch (signIn.kind) {
    case "checking":
      return {
        signIn,
        effects: [askingLater({ kind: "see_account", sign_in: signIn.mark }, ASKED_AGAIN_AFTER_SECONDS)],
      };
    case "signing_in":
      return {
        signIn,
        effects: [askingLater({ kind: "sign_in", google_id_token: signIn.idToken }, ASKED_AGAIN_AFTER_SECONDS)],
      };
    case "signed_in":
      return unchanged(signIn);
    case "signed_out":
      throw new Error(`The page's sign-in got no answer while ${signIn.kind}`);
  }
}

export const signInHandlers: SignInHandlers<SignInHappening> = {
  ...accountHandlers,
  front_desk_answered: (signIn, answered) => {
    const { asked, text } = answered;
    if (("sign_in" in asked ? asked.sign_in : null) !== markHeld(signIn)) {
      return unchanged(signIn);
    }
    const answer = answerIn(asked.kind, text);
    if (answer?.kind === "signed_out") {
      return {
        signIn: {
          kind: "signed_out",
          googleClientId: answer.google_client_id,
          googleButton: "offered",
          group: signIn.group,
          speechModels: signIn.speechModels,
        },
        effects: [keeping({ signIn: null }), ...(asked.kind === "buy" ? [{ kind: "close_checkout" } as const] : [])],
      };
    }
    return onAnswer({ handlers: ANSWERS, handled: ["signed_out"] }, signIn, answered) ?? unchanged(signIn);
  },
  sign_in_unanswered: (signIn) =>
    signIn.kind === "checking" || signIn.kind === "signing_in"
      ? { signIn: { ...signIn, silent: true }, effects: [] }
      : unchanged(signIn),
  google_button_failed: (signIn) => {
    assertSignedOut(signIn);
    return { signIn: { ...signIn, googleButton: "failed" }, effects: [] };
  },
  google_again_tapped: (signIn) => {
    assertSignedOut(signIn);
    return { signIn: { ...signIn, googleButton: "offered" }, effects: [] };
  },
  google_signed_in: (signIn, { idToken }) => {
    assertSignedOut(signIn);
    return {
      signIn: { kind: "signing_in", idToken, group: signIn.group, speechModels: signIn.speechModels, silent: false },
      effects: [askingToSignIn(idToken), awaitingSilence],
    };
  },
  sign_out_tapped: (signIn) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person signed out while ${signIn.kind}`);
    }
    const again = checking({ signIn: null, lastStart: null });
    const signingOut = asking({ kind: "sign_out", sign_in: signIn.sign_in });
    return { signIn: again.signIn, effects: [keeping({ signIn: null }), signingOut, ...again.effects] };
  },
};

function assertSignedOut(signIn: SignInState): asserts signIn is Extract<SignInState, { readonly kind: "signed_out" }> {
  if (signIn.kind !== "signed_out") {
    throw new Error(`The page got a happening for Google's button while ${signIn.kind}`);
  }
}

function unchanged(signIn: SignInState): SignInStep {
  return { signIn, effects: [] };
}
