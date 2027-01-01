import type { AccountShown, EndSessionFirst, Money, SignInMark } from "../wire/front_desk_asks";
import { type AnsweredTo, type AskEffect, asking, UNREACHED } from "./front_desk";
import type { AccountHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { type AccountAnswered, newsIn } from "./overtaken";
import {
  deletingOnceTapsAreKept,
  type GroupAskedOf,
  isGoing,
  ownVoiceTapped,
  tapAnswered,
  tapsStillThere,
  tapUnanswered,
  whichIsYou,
} from "./own_voices";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { putBack, type RemovalShown, removalAnswered, removalShown, removalsStillMeant } from "./removal";
import type { Account, RowAsk, SignedIn, SignInState } from "./sign_in";
import { askingForSpeechModels, sizeChosen, speechModelsTold } from "./speech_models";
import type { SignInAnswers, SignInHandlers, SignInStep } from "./step";

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => ({
    signIn: { ...account, buyNote: null },
    effects: [asking({ kind: "buy", sign_in: account.sign_in, offer })],
  })),
  delete_account_tapped: signedIn(deletingOnceTapsAreKept),
  own_voice_tapped: signedIn((account, { voice }) => ownVoiceTapped(account, voice)),
  group_chosen: signedIn((account, { group }) => ({ signIn: { ...account, group }, effects: [] })),
  model_size_chosen: signedIn((account, { of, size }) => ({ signIn: sizeChosen(account, of, size), effects: [] })),
  group_named: signedIn((account, { name }) => {
    if (name.trim() === "" || account.newGroup === "asking") {
      return { signIn: account, effects: [] };
    }
    return {
      signIn: { ...account, newGroup: "asking" },
      effects: [asking({ kind: "make_group", sign_in: account.sign_in, name })],
    };
  }),
};

export const accountAnswers: SignInAnswers<
  | "buy"
  | "refund"
  | "delete_account"
  | "remove_member"
  | "say_whose_voice"
  | "delete_voice"
  | "make_group"
  | "see_speech_models"
> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { signIn: { ...account, buyNote: "Buying couldn't start. Try again." }, effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  refund: signedIn((before, answer, to) => {
    const account = removalAnswered(before, to.asked, null);
    return answer?.kind === "refundable_changed"
      ? accountTold({ ...account, refund: "changed" }, answer.account, to)
      : rowAnswered(account, answer, { row: "refund", to });
  }),
  delete_account: signedIn((account, answer, to) => rowAnswered(account, answer, { row: "deletion", to })),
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
  see_speech_models: signedIn(speechModelsTold),
  make_group: signedIn((account, answer, { at }) =>
    answer === null
      ? { signIn: { ...account, newGroup: "unreached" }, effects: [] }
      : {
          signIn: {
            ...account,
            toldAt: at,
            groups: [...account.groups.filter(({ id }) => id !== answer.group.id), answer.group],
            group: answer.group,
            newGroup: null,
          },
          effects: [askingAccount(account.sign_in)],
        },
  ),
};

function signedIn<Rest extends readonly unknown[]>(
  then: (account: SignedIn, ...rest: Rest) => SignInStep,
): (signIn: SignInState, ...rest: Rest) => SignInStep {
  return (signIn, ...rest) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The page got what comes only while signed in while ${signIn.kind}`);
    }
    return then(signIn, ...rest);
  };
}

function rowAnswered(
  account: SignedIn,
  answer: AccountShown | EndSessionFirst | null,
  { row, to }: { readonly row: "refund" | "deletion"; readonly to: AnsweredTo<"refund" | "delete_account"> },
): SignInStep {
  switch (answer?.kind) {
    case undefined:
      return { signIn: { ...account, [row]: "unreached" }, effects: [askingAccount(account.sign_in)] };
    case "end_session_first":
      return { signIn: { ...account, [row]: "hosting" }, effects: [] };
    case "account_shown":
      return accountTold({ ...account, [row]: null }, answer, to);
  }
}

function hasRemoved(
  account: SignedIn,
  answer: AccountShown | null,
  to: AnsweredTo<"remove_member" | "delete_voice">,
): SignInStep {
  return answer === null
    ? { signIn: removalAnswered(account, to.asked, "unreached"), effects: [askingAccount(account.sign_in)] }
    : accountTold(removalAnswered(account, to.asked, null), answer, to);
}

export function accountTold(
  signIn: SignInState,
  answer: AccountShown,
  to: AccountAnswered,
): SignInStep & { readonly signIn: SignedIn } {
  const before = signIn.kind === "signed_in" ? signIn : null;
  const { facts, isOvertaken } = newsIn(before, answer, to);
  const { groups, voices } = facts;
  return {
    signIn: {
      ...facts,
      kind: "signed_in",
      sign_in: answer.sign_in,
      group: groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null,
      speechModels: signIn.speechModels,
      offered: before?.offered ?? null,
      buyNote: null,
      removals: removalsStillMeant(before, facts),
      refund: before?.refund ?? null,
      deletion: before?.deletion ?? null,
      ownTaps: before === null ? [] : tapsStillThere(before, voices),
      keepsTap: before?.keepsTap ?? false,
      newGroup: unread(before?.newGroup ?? null),
    },
    effects: [
      keeping({ signIn: answer.sign_in }),
      ...(before === null ? [askingForSpeechModels(answer, 0)] : []),
      ...(isOvertaken ? [askingAccount(answer.sign_in)] : []),
    ],
  };
}

const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);

export function askedAgain(signIn: SignInState): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  return {
    signIn: {
      ...signIn,
      removals: putBack(signIn),
      refund: null,
      deletion: isGoing(signIn) ? signIn.deletion : null,
      newGroup: unread(signIn.newGroup),
    },
    effects: [askingAccount(signIn.sign_in)],
  };
}

export function askingAccount(mark: SignInMark | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

function refundSays(refund: Account["refund"], { refundable, refunded, refund_days }: Money): string | null {
  const wasMade = refund === null || (refund !== "hosting" && refundable === null);
  if (refunded !== null && wasMade) {
    return `${refunded} refunded. It can take up to ${refund_days} days.`;
  }
  return refund === "changed" ? "The amount has changed, so this refund wasn't made." : rowSays(refund);
}

function rowSays(ask: RowAsk): string | null {
  switch (ask) {
    case null:
    case "asking":
      return null;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return UNREACHED;
  }
}

export interface AccountPanelShown {
  readonly money: MoneyShown | null;
  readonly deletion: DeletionShown | null;
}

export interface DeletionShown {
  readonly line: string;
  readonly note: string | null;
  readonly ready: boolean;
  readonly whichIsYou: readonly GroupAskedOf[];
}

export interface MoneyShown {
  readonly credits: string;
  readonly buying: BuyingShown | null;
  readonly refund: RefundShown | null;
}

export interface BuyingShown {
  readonly offers: Money["buy_offers"];
  readonly terms: string;
  readonly note: string | null;
}

export interface RefundShown {
  readonly says: string | null;
  readonly button: RemovalShown | null;
}

export function latestReceiptShown(page: PageHeld, time: TimeShown): ReceiptShown | null {
  const { signIn } = pageIn(page);
  const latest = signIn.kind === "signed_in" ? signIn.money?.receipts[0] : undefined;
  return latest === undefined ? null : receiptShown(latest, time);
}

export function accountShown(page: PageHeld): AccountPanelShown | null {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in") {
    return null;
  }
  const { money, members } = signIn;
  return {
    money: moneyShown(signIn),
    deletion:
      members === null
        ? null
        : {
            line: deletingDoes(money),
            note: deletionSays(signIn),
            ready: !isGoing(signIn),
            whichIsYou: whichIsYou(signIn),
          },
  };
}

function deletionSays({ deletion }: Account): string | null {
  switch (deletion) {
    case "keeping_taps":
    case "asking":
      return "Deleting your Account.";
    case "not_yours":
      return "A name you tapped can't be chosen any more.";
    case "hosting":
    case "unreached":
    case null:
      return rowSays(deletion);
  }
}

function deletingDoes(money: Money | null): string {
  const refundable = money?.refundable ?? null;
  const refunds = refundable === null ? "" : ` Your remaining ${refundable} will be refunded to your card.`;
  return `Your account and personal information will be deleted.${refunds} This can't be undone.`;
}

export function moneyShown(signIn: SignInState): MoneyShown | null {
  if (signIn.kind !== "signed_in" || signIn.money === null) {
    return null;
  }
  const { money, buyNote, refund } = signIn;
  const { credits, buy_offers: offers, buy_terms: terms, refundable, refunded } = money;
  return {
    credits,
    buying: offers.length > 0 ? { offers, terms, note: buyNote } : null,
    refund:
      refundable === null && refunded === null && refund !== "changed"
        ? null
        : {
            says: refundSays(refund, money),
            button: refundable === null ? null : removalShown(signIn, { kind: "refund", amount: refundable }),
          },
  };
}
