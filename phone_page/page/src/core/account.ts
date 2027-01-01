import type { AccountShown, EndSessionFirst, Money } from "../wire/front_desk_asks";
import { asksOnceTold, asksSettled, NOTHING_ASKED, signedIn } from "./account_asks";
import type { AccountHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { type GroupAskedOf, isGoing, whichIsYou } from "./own_voices";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { failedRefundIn, type RemovalShown, removalShown, whyFailed } from "./removal";
import type { Account, AskFailed, SignedIn, SignInState } from "./sign_in";
import { askingForSpeechModels, sizeChosen, speechModelsTold } from "./speech_models";
import type { SignInAnswers, SignInHandlers, SignInStep } from "./step";

export const choiceHandlers: SignInHandlers<
  Extract<AccountHappening, { readonly kind: "group_chosen" | "model_size_chosen" }>
> = {
  group_chosen: signedIn((account, { group }) => ({ signIn: { ...account, group }, effects: [] })),
  model_size_chosen: signedIn((account, { of, size }) => ({ signIn: sizeChosen(account, of, size), effects: [] })),
};

export const accountAnswers: SignInAnswers<keyof typeof asksSettled | "see_speech_models"> = {
  buy: signedIn(asksSettled.buy),
  make_group: signedIn(asksSettled.make_group),
  refund: toldThen(asksSettled.refund),
  delete_account: toldThen(asksSettled.delete_account),
  remove_member: toldThen(asksSettled.remove_member),
  delete_voice: toldThen(asksSettled.delete_voice),
  say_whose_voice: toldThen(asksSettled.say_whose_voice),
  see_speech_models: signedIn(speechModelsTold),
};

function toldThen<Answer extends AccountShown | EndSessionFirst, To>(
  settles: (account: SignedIn, answer: Answer | null, to: To) => SignInStep,
): (signIn: SignInState, answer: Answer | null, to: To) => SignInStep {
  return signedIn((account, answer: Answer | null, to: To) => {
    if (answer?.kind !== "account_shown") {
      return settles(account, answer, to);
    }
    const told = accountTold(account, answer);
    const settled = settles(told.signIn, answer, to);
    return { signIn: settled.signIn, effects: [...told.effects, ...settled.effects] };
  });
}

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

function refundSays(failed: AskFailed | null, { refundable, refunded, refund_days }: Money): string | null {
  const wasMade = failed === null || (failed === "unreached" && refundable === null);
  return refunded !== null && wasMade
    ? `${refunded} refunded. It can take up to ${refund_days} days.`
    : whyFailed(failed);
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

function deletionSays({ asks: { deletion } }: Account): string | null {
  switch (deletion) {
    case "keeping_taps":
    case "asking":
      return "Deleting your Account.";
    case "not_yours":
      return "A name you tapped can't be chosen any more.";
    case "hosting":
    case "unreached":
    case null:
      return whyFailed(deletion);
  }
}

function deletingDoes(money: Money | null): string {
  const refundable = money?.refundable ?? null;
  const refunds = refundable === null ? "" : ` Your remaining ${refundable} will be refunded to your card.`;
  return `Your account and personal information will be deleted.${refunds} This can't be undone.`;
}

const BUYING_FAILED = "Buying couldn't start. Try again.";

export function moneyShown(signIn: SignInState): MoneyShown | null {
  if (signIn.kind !== "signed_in" || signIn.money === null) {
    return null;
  }
  const { money, asks } = signIn;
  const { credits, buy_offers: offers, buy_terms: terms, refundable, refunded } = money;
  return {
    credits,
    buying: offers.length > 0 ? { offers, terms, note: asks.buying === null ? null : BUYING_FAILED } : null,
    refund:
      refundable === null && refunded === null
        ? null
        : {
            says: refundSays(failedRefundIn(asks.removals), money),
            button: refundable === null ? null : removalShown(signIn, { kind: "refund", amount: refundable }),
          },
  };
}
