import type { AccountShown, SignInMark } from "../wire/front_desk_asks";
import { type AskEffect, asking } from "./front_desk";
import type { AccountAskHappening } from "./happening";
import { keeping } from "./kept";
import {
  deletingOnceTapsAreKept,
  isGoing,
  ownVoiceTapped,
  tapAnswered,
  tapsStillThere,
  tapUnanswered,
} from "./own_voices";
import { allPutBack, type RemovalAsk, refundStillMeant, removalAnswered, removalTapped, stillAsked } from "./removal";
import { type AccountAsks, asksChanged, type SignedIn, type SignInState } from "./sign_in";
import { askingForSpeechModels } from "./speech_models";
import { type SignInAnswers, type SignInHandlers, type SignInStep, signedIn } from "./step";

const NOTHING_ASKED: AccountAsks = {
  refund: null,
  removals: [],
  deletion: null,
  ownTaps: [],
  keepsTap: false,
  newGroup: null,
  buying: null,
};

export function accountTold(signIn: SignInState, answer: AccountShown): SignInStep & { readonly signIn: SignedIn } {
  const { groups } = answer;
  const before = signIn.kind === "signed_in" ? signIn : null;
  return {
    signIn: {
      ...answer,
      kind: "signed_in",
      group: groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null,
      speechModels: signIn.speechModels,
      offered: before?.offered ?? null,
      asks: asksOnceTold(before?.asks ?? NOTHING_ASKED, answer),
    },
    effects: [keeping({ signIn: answer.sign_in }), ...(before === null ? [askingForSpeechModels(answer, 0)] : [])],
  };
}

function asksOnceTold(asks: AccountAsks, { money, voices }: AccountShown): AccountAsks {
  return {
    refund: refundStillMeant(asks, money),
    removals: asks.removals,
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
        refund: asks.refund?.stage === "asking" ? asks.refund : null,
        removals: stillAsked(asks.removals),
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

export const askHandlers: SignInHandlers<AccountAskHappening> = {
  removal_tapped: signedIn((account, { of }) => removalTapped(account, of)),
  elsewhere_tapped: (signIn) => ({
    signIn: signIn.kind === "signed_in" ? asksChanged(signIn, allPutBack(signIn.asks)) : signIn,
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

export const askAnswers: SignInAnswers<
  "buy" | "make_group" | "refund" | "delete_account" | "remove_member" | "delete_voice" | "say_whose_voice"
> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { signIn: asksChanged(account, { buying: "unreached" }), effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  make_group: signedIn((account, answer) =>
    answer === null
      ? { signIn: asksChanged(account, { newGroup: "unreached" }), effects: [] }
      : {
          signIn: { ...asksChanged(account, { newGroup: null }), group: answer.group },
          effects: [askingAccount(account.sign_in)],
        },
  ),
  refund: signedIn((account, answer) => {
    switch (answer?.kind) {
      case undefined:
        return unreached(asksChanged(account, { refund: { stage: "offered", failed: "unreached" } }));
      case "end_session_first":
        return { signIn: asksChanged(account, { refund: { stage: "offered", failed: "hosting" } }), effects: [] };
      case "account_shown":
        return accountTold(asksChanged(account, { refund: null }), answer);
    }
  }),
  delete_account: signedIn((account, answer) =>
    answer === null
      ? unreached(asksChanged(account, { deletion: "unreached" }))
      : { signIn: asksChanged(account, { deletion: "hosting" }), effects: [] },
  ),
  remove_member: signedIn(hasRemoved),
  delete_voice: signedIn(hasRemoved),
  say_whose_voice: signedIn((account, answer, { asked }) => {
    if (answer === null) {
      return tapUnanswered(account);
    }
    const told = accountTold(account, answer);
    const next = tapAnswered(told.signIn, asked);
    return { signIn: next.signIn, effects: [...told.effects, ...next.effects] };
  }),
};

function hasRemoved(
  account: SignedIn,
  answer: AccountShown | null,
  { asked }: { readonly asked: RemovalAsk },
): SignInStep {
  return answer === null
    ? unreached(removalAnswered(account, asked, "unreached"))
    : accountTold(removalAnswered(account, asked, null), answer);
}

const unreached = (signIn: SignedIn): SignInStep => ({ signIn, effects: [askingAccount(signIn.sign_in)] });
