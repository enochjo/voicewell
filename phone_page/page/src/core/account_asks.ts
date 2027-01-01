import type { AccountShown, SignInMark } from "../wire/front_desk_asks";
import { type AnsweredTo, ASKED_AGAIN_AFTER_SECONDS, type AskEffect, asking, askingLater } from "./front_desk";
import type { AccountAskHappening } from "./happening";
import { keeping } from "./kept";
import { type AccountAnswered, isNewerAskOut, newsIn, newsOfGroupMade } from "./overtaken";
import {
  deletingOnceTapsAreKept,
  isGoing,
  ownVoiceTapped,
  tapAnswered,
  tapsStillThere,
  tapUnanswered,
} from "./own_voices";
import { allPutBack, refundStillMeant, removalAnswered, removalTapped, stillAsked } from "./removal";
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
};

export function accountTold(
  signIn: SignInState,
  answer: AccountShown,
  to: AccountAnswered,
): SignInStep & { readonly signIn: SignedIn } {
  const before = signIn.kind === "signed_in" ? signIn : null;
  const { facts, asksAnew } = newsIn(before, answer, to);
  const { groups } = facts;
  return {
    signIn: {
      ...facts,
      kind: "signed_in",
      sign_in: answer.sign_in,
      group: groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null,
      speechModels: signIn.speechModels,
      offered: before?.offered ?? null,
      asks: asksOnceTold(before?.asks ?? NOTHING_ASKED, facts),
    },
    effects: [
      keeping({ signIn: answer.sign_in }),
      ...(before === null ? [askingForSpeechModels(answer)] : []),
      ...(asksAnew ? [askingAccount(answer.sign_in)] : []),
    ],
  };
}

export function accountSeen(
  signIn: SignInState,
  answer: AccountShown | null,
  to: AnsweredTo<"see_account">,
): SignInStep {
  if (answer !== null) {
    return accountTold(signIn, answer, to);
  }
  const effects = [askingLater(to.asked, ASKED_AGAIN_AFTER_SECONDS)];
  if (signIn.kind !== "signed_in") {
    return { signIn, effects };
  }
  return isNewerAskOut(signIn, to) ? { signIn, effects: [] } : { signIn: { ...signIn, askedAnewAt: to.at }, effects };
}

function asksOnceTold(asks: AccountAsks, { money, voices }: Pick<AccountShown, "money" | "voices">): AccountAsks {
  return {
    refund: refundStillMeant(asks, money),
    removals: asks.removals,
    deletion: asks.deletion,
    ownTaps: tapsStillThere(asks, voices),
    keepsTap: asks.keepsTap,
    newGroup: unanswered(asks.newGroup),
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
  delete_account_tapped: signedIn((account, { refundable }) => deletingOnceTapsAreKept(account, refundable)),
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
  "make_group" | "refund" | "delete_account" | "remove_member" | "delete_voice" | "say_whose_voice"
> = {
  make_group: signedIn((account, answer, { at }) =>
    answer === null
      ? { signIn: asksChanged(account, { newGroup: "unreached" }), effects: [] }
      : {
          signIn: {
            ...asksChanged(account, { newGroup: null }),
            ...newsOfGroupMade(account, answer.group, at),
            group: answer.group,
          },
          effects: [askingAccount(account.sign_in)],
        },
  ),
  refund: signedIn((account, answer, to) => {
    switch (answer?.kind) {
      case undefined:
        return unreached(asksChanged(account, { refund: { stage: "offered", failed: "unreached" } }));
      case "end_session_first":
        return { signIn: asksChanged(account, { refund: { stage: "offered", failed: "hosting" } }), effects: [] };
      case "account_shown":
        return accountTold(asksChanged(account, { refund: null }), answer, to);
      case "refundable_changed":
        return accountTold(
          asksChanged(account, { refund: { stage: "offered", failed: "changed" } }),
          answer.account,
          to,
        );
    }
  }),
  delete_account: signedIn((account, answer, to) => {
    switch (answer?.kind) {
      case undefined:
        return unreached(asksChanged(account, { deletion: { stage: "offered", failed: "unreached" } }));
      case "end_session_first":
        return { signIn: asksChanged(account, { deletion: { stage: "offered", failed: "hosting" } }), effects: [] };
      case "refundable_changed":
        return accountTold(
          asksChanged(account, { deletion: { stage: "offered", failed: "changed" } }),
          answer.account,
          to,
        );
    }
  }),
  remove_member: signedIn(hasRemoved),
  delete_voice: signedIn(hasRemoved),
  say_whose_voice: signedIn((account, answer, to) => {
    if (answer === null) {
      return tapUnanswered(account);
    }
    const told = accountTold(account, answer, to);
    const next = tapAnswered(told.signIn, to.asked);
    return { signIn: next.signIn, effects: [...told.effects, ...next.effects] };
  }),
};

function hasRemoved(
  account: SignedIn,
  answer: AccountShown | null,
  to: AnsweredTo<"remove_member" | "delete_voice">,
): SignInStep {
  return answer === null
    ? unreached(removalAnswered(account, to.asked, "unreached"))
    : accountTold(removalAnswered(account, to.asked, null), answer, to);
}

const unreached = (signIn: SignedIn): SignInStep => ({ signIn, effects: [askingAccount(signIn.sign_in)] });
