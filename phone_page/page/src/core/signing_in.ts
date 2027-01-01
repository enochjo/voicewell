import type { AccountShown, SignedOut } from "../wire/front_desk_asks";
import { choiceHandlers } from "./account";
import { accountTold, askAnswers, askHandlers, askingAccount } from "./account_asks";
import {
  type AnsweredTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type Asked,
  answerIn,
  asking,
  askingLater,
  onAnswer,
  SILENT_AFTER_SECONDS,
} from "./front_desk";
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

const ANSWERS: SignInAnswers<"see_account" | "sign_in" | "see_speech_models" | keyof typeof askAnswers> = {
  ...askAnswers,
  see_speech_models: signedIn(speechModelsTold),
  see_account: afterSignIn,
  sign_in: afterSignIn,
};

function afterSignIn(
  signIn: SignInState,
  answer: AccountShown | null,
  to: AnsweredTo<"see_account" | "sign_in">,
): SignInStep {
  if (answer !== null) {
    return accountTold(signIn, answer, to);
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
  ...choiceHandlers,
  ...askHandlers,
  front_desk_answered: (signIn, answered) => {
    const { asked, text } = answered;
    if (("sign_in" in asked ? asked.sign_in : null) !== markHeld(signIn)) {
      return { signIn, effects: closingCheckoutOf(asked) };
    }
    const answer = answerIn(asked.kind, text);
    if (answer?.kind === "signed_out") {
      const signsIn = signInWay(answer);
      if (signsIn.kind === "host_link" && signIn.kind === "checking" && signIn.untriedHostLink !== null) {
        return tryingHostLink(signIn, signIn.untriedHostLink);
      }
      return {
        signIn: {
          kind: "signed_out",
          signsIn,
          group: signIn.group,
          speechModels: signIn.speechModels,
        },
        effects: [keeping({ signIn: null }), ...closingCheckoutOf(asked)],
      };
    }
    return onAnswer({ handlers: ANSWERS, handled: ["signed_out"] }, signIn, answered) ?? unchanged(signIn);
  },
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
  sign_out_tapped: (signIn) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person signed out while ${signIn.kind}`);
    }
    const again = checking({ signIn: null, lastStart: null }, null);
    const signingOut = asking({ kind: "sign_out", sign_in: signIn.sign_in });
    return { signIn: again.signIn, effects: [keeping({ signIn: null }), signingOut, ...again.effects] };
  },
};

const closingCheckoutOf = ({ kind }: Asked): readonly Effect[] => (kind === "buy" ? [{ kind: "close_checkout" }] : []);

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
