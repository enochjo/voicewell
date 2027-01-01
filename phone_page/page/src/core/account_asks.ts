import type { AccountShown, EndSessionFirst, SignInMark } from "../wire/front_desk_asks";
import { type AnswerHandlers, type AskEffect, asking } from "./front_desk";
import type { AccountHappening, RemovalHappening } from "./happening";
import {
  deletingOnceTapsAreKept,
  isGoing,
  ownVoiceTapped,
  tapAnswered,
  tapsStillThere,
  tapUnanswered,
} from "./own_voices";
import { allPutBack, removalAnswered, removalsStillMeant, removalTapped } from "./removal";
import { type AccountAsks, type AskFailed, asksChanged, type SignedIn, type SignInState } from "./sign_in";
import type { SignInHandlers, SignInStep } from "./step";

export const NOTHING_ASKED: AccountAsks = {
  removals: [],
  deletion: null,
  ownTaps: [],
  keepsTap: false,
  newGroup: null,
  buying: null,
};

export function asksOnceTold(asks: AccountAsks, { money, voices }: AccountShown): AccountAsks {
  return {
    removals: removalsStillMeant(asks, money),
    deletion: asks.deletion,
    ownTaps: tapsStillThere(asks, voices),
    keepsTap: asks.keepsTap,
    newGroup: unanswered(asks.newGroup),
    buying: null,
  };
}

export function askedAgain(signIn: SignInState): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  const { asks } = signIn;
  return {
    signIn: {
      ...signIn,
      asks: {
        removals: asks.removals.filter(({ stage }) => stage === "asking"),
        deletion: isGoing(signIn) ? asks.deletion : null,
        ownTaps: asks.ownTaps,
        keepsTap: asks.keepsTap,
        newGroup: unanswered(asks.newGroup),
        buying: asks.buying,
      },
    },
    effects: [askingAccount(signIn.sign_in)],
  };
}

const unanswered = (ask: AccountAsks["newGroup"]) => (ask === "asking" ? ask : null);

export function askingAccount(mark: SignInMark | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

type AskHappening =
  | RemovalHappening
  | Exclude<AccountHappening, { readonly kind: "group_chosen" | "model_size_chosen" }>;

export const askHandlers: SignInHandlers<AskHappening> = {
  removal_tapped: signedIn((account, { of }) => removalTapped(account, of)),
  elsewhere_tapped: (signIn) => ({
    signIn: signIn.kind === "signed_in" ? asksChanged(signIn, { removals: allPutBack(signIn.asks) }) : signIn,
    effects: [],
  }),
  buy_tapped: signedIn((account, { offer }) => ({
    signIn: asksChanged(account, { buying: null }),
    effects: [asking({ kind: "buy", sign_in: account.sign_in, offer })],
  })),
  delete_account_tapped: signedIn(deletingOnceTapsAreKept),
  own_voice_tapped: signedIn((account, { voice }) => ownVoiceTapped(account, voice)),
  group_named: signedIn((account, { name }) => {
    if (name.trim() === "" || account.asks.newGroup === "asking") {
      return { signIn: account, effects: [] };
    }
    return {
      signIn: asksChanged(account, { newGroup: "asking" }),
      effects: [asking({ kind: "make_group", sign_in: account.sign_in, name })],
    };
  }),
};

type AskSettled =
  | "buy"
  | "make_group"
  | "refund"
  | "delete_account"
  | "remove_member"
  | "delete_voice"
  | "say_whose_voice";

export const asksSettled: AnswerHandlers<AskSettled, SignedIn, SignInStep, { readonly kind: "signed_out" }> = {
  buy: (account, answer) =>
    answer === null
      ? { signIn: asksChanged(account, { buying: "unreached" }), effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  make_group: (account, answer) =>
    answer === null
      ? { signIn: asksChanged(account, { newGroup: "unreached" }), effects: [] }
      : {
          signIn: { ...asksChanged(account, { newGroup: null }), group: answer.group },
          effects: [askingAccount(account.sign_in)],
        },
  refund: settledBy(removalAnswered),
  remove_member: settledBy(removalAnswered),
  delete_voice: settledBy(removalAnswered),
  delete_account: settledBy((account, _asked, deletion) => asksChanged(account, { deletion })),
  say_whose_voice: (account, answer, { asked }) =>
    answer === null ? tapUnanswered(account) : tapAnswered(account, asked),
};

function settledBy<Ask>(settles: (account: SignedIn, asked: Ask, failed: AskFailed | null) => SignedIn) {
  return (
    account: SignedIn,
    answer: AccountShown | EndSessionFirst | null,
    { asked }: { readonly asked: Ask },
  ): SignInStep => {
    const failed = failedBy(answer);
    return {
      signIn: settles(account, asked, failed),
      effects: failed === "unreached" ? [askingAccount(account.sign_in)] : [],
    };
  };
}

function failedBy(answer: AccountShown | EndSessionFirst | null): AskFailed | null {
  switch (answer?.kind) {
    case undefined:
      return "unreached";
    case "end_session_first":
      return "hosting";
    case "account_shown":
      return null;
  }
}

export function signedIn<Rest extends readonly unknown[]>(
  then: (account: SignedIn, ...rest: Rest) => SignInStep,
): (signIn: SignInState, ...rest: Rest) => SignInStep {
  return (signIn, ...rest) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The page got what comes only while signed in while ${signIn.kind}`);
    }
    return then(signIn, ...rest);
  };
}
