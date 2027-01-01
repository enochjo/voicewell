import type { SignedOut } from "../wire/front_desk_asks";
import { choiceHandlers } from "./account";
import { accountSeen, accountTold, askAnswers, askHandlers, askingAccount } from "./account_asks";
import { onAnswer, type WantedAnswer } from "./answers_wanted";
import { asking, SILENT_AFTER_SECONDS } from "./front_desk";
import type { SignInHappening } from "./happening";
import { type Kept, keeping } from "./kept";
import type { GoogleButtonShown, HostLink, SignInState, SignInWay } from "./sign_in";
import { speechModelsTold } from "./speech_models";
import { type Effect, type SignInAnswers, type SignInHandlers, type SignInStep, signedIn } from "./step";

const awaitingSilence: Effect = {
  kind: "later",
  seconds: SILENT_AFTER_SECONDS,
  happening: { kind: "sign_in_unanswered" },
};

type Checking = Extract<SignInState, { readonly kind: "checking" }>;

export function checking(
  { signIn: mark, lastStart }: Pick<Kept, "signIn" | "lastStart">,
  untriedHostLink: HostLink | null,
): SignInStep {
  return {
    signIn: {
      kind: "checking",
      mark,
      untriedHostLink,
      group: lastStart?.group ?? null,
      speechModels: lastStart?.speechModels ?? null,
      silent: false,
    },
    effects: [askingAccount(mark), awaitingSilence],
  };
}

function tryingHostLink(signIn: Checking, { mark }: HostLink): SignInStep {
  return {
    signIn: { ...signIn, mark, untriedHostLink: null, silent: false },
    effects: [askingAccount(mark), awaitingSilence],
  };
}

function askingToSignIn(idToken: string): Effect {
  return asking({ kind: "sign_in", google_id_token: idToken });
}

const ANSWERS: SignInAnswers<"see_account" | "sign_in" | "see_speech_models" | keyof typeof askAnswers> = {
  ...askAnswers,
  see_speech_models: signedIn(speechModelsTold),
  see_account: accountSeen,
  sign_in: accountTold,
};

export function signInAnswered(signIn: SignInState, answered: WantedAnswer): SignInStep {
  if (answered.answer?.kind !== "signed_out") {
    return onAnswer({ handlers: ANSWERS, handled: ["signed_out"] }, signIn, answered) ?? unchanged(signIn);
  }
  const signsIn = signInWay(answered.answer);
  if (signsIn.kind === "host_link" && signIn.kind === "checking" && signIn.untriedHostLink !== null) {
    return tryingHostLink(signIn, signIn.untriedHostLink);
  }
  return {
    signIn: { kind: "signed_out", signsIn, group: signIn.group, speechModels: signIn.speechModels },
    effects: [keeping({ signIn: null })],
  };
}

export const signInHandlers: SignInHandlers<SignInHappening> = {
  ...choiceHandlers,
  ...askHandlers,
  sign_in_unanswered: (signIn) =>
    signIn.kind === "checking" || signIn.kind === "signing_in"
      ? { signIn: { ...signIn, silent: true }, effects: [] }
      : unchanged(signIn),
  google_button_failed: (signIn) => {
    assertOnGoogle(signIn);
    return { signIn: { ...signIn, signsIn: { ...signIn.signsIn, stage: "failed" } }, effects: [] };
  },
  google_again_tapped: (signIn) => {
    assertOnGoogle(signIn);
    return { signIn: { ...signIn, signsIn: { ...signIn.signsIn, stage: "offered" } }, effects: [] };
  },
  google_signed_in: (signIn, { idToken }) => {
    assertOnGoogle(signIn);
    return {
      signIn: { kind: "signing_in", idToken, group: signIn.group, speechModels: signIn.speechModels, silent: false },
      effects: [askingToSignIn(idToken), awaitingSilence],
    };
  },
  page_seen_again: (signIn) => ({
    signIn,
    effects: signIn.kind === "signed_in" ? [askingAccount(signIn.sign_in)] : [],
  }),
  sign_out_tapped: (signIn) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person signed out while ${signIn.kind}`);
    }
    const again = checking({ signIn: null, lastStart: null }, null);
    const signingOut = asking({ kind: "sign_out", sign_in: signIn.sign_in });
    return { signIn: again.signIn, effects: [keeping({ signIn: null }), signingOut, ...again.effects] };
  },
};

function signInWay({ signs_in: way }: SignedOut): SignInWay {
  switch (way.kind) {
    case "by_google":
      return { kind: "google", clientId: way.client_id, stage: "offered" };
    case "by_host_link":
      return { kind: "host_link" };
  }
}

function assertOnGoogle(
  signIn: SignInState,
): asserts signIn is Extract<SignInState, { readonly kind: "signed_out" }> & { readonly signsIn: GoogleButtonShown } {
  if (signIn.kind !== "signed_out" || signIn.signsIn.kind !== "google") {
    throw new Error(`The page got a happening for Google's button while ${signIn.kind}`);
  }
}

function unchanged(signIn: SignInState): SignInStep {
  return { signIn, effects: [] };
}
