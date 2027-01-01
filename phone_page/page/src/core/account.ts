import { BUY_FORM, type Money, type SignInMark } from "../wire/front_desk_asks";
import { whyFailed } from "./front_desk";
import type { AccountChoiceHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type GroupAskedOf, isGoing, whichIsYou } from "./own_voices";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { type RemovalShown, refundShown } from "./removal";
import type { Account, RefundFailed, SignInState } from "./sign_in";
import { sizeChosen } from "./speech_models";
import { type SignInHandlers, signedIn } from "./step";

export const choiceHandlers: SignInHandlers<AccountChoiceHappening> = {
  group_chosen: signedIn((account, { group }) => ({ signIn: { ...account, group }, effects: [] })),
  model_size_chosen: signedIn((account, { of, size }) => ({ signIn: sizeChosen(account, of, size), effects: [] })),
};

function refundSays(failed: RefundFailed | null, { refundable, refunded, refund_days }: Money): string | null {
  const wasMade = failed === null || (failed !== "hosting" && refundable === null);
  if (refunded !== null && wasMade) {
    return `${refunded} refunded. It can take up to ${refund_days} days.`;
  }
  return failed === "changed" ? "The amount has changed, so this refund wasn't made." : whyFailed(failed);
}

export interface AccountPanelShown {
  readonly money: MoneyShown | null;
  readonly deletion: DeletionShown | null;
}

export interface DeletionShown {
  readonly line: string;
  readonly refundable: string | null;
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
  readonly form: BuyFormShown;
}

interface BuyFormShown {
  readonly to: string;
  readonly signIn: { readonly name: string; readonly value: SignInMark };
  readonly offer: { readonly name: string };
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
            ...deletingDoes(money?.refundable ?? null),
            note: deletionSays(signIn),
            ready: !isGoing(signIn),
            whichIsYou: whichIsYou(signIn),
          },
  };
}

function deletionSays({ asks: { deletion } }: Account): string | null {
  if (deletion === null) {
    return null;
  }
  if (deletion.stage !== "offered") {
    return "Deleting your Account.";
  }
  switch (deletion.failed) {
    case "not_yours":
      return "A name you tapped can't be chosen any more.";
    case "changed":
      return "Your refund has changed, so your Account wasn't deleted.";
    case "hosting":
    case "unreached":
      return whyFailed(deletion.failed);
  }
}

function deletingDoes(refundable: string | null): Pick<DeletionShown, "line" | "refundable"> {
  const refunds = refundable === null ? "" : ` Your remaining ${refundable} will be refunded to your card.`;
  return {
    line: `Your account and personal information will be deleted.${refunds} This can't be undone.`,
    refundable,
  };
}

const buyForm = (mark: SignInMark): BuyFormShown => ({
  to: BUY_FORM.path,
  signIn: { name: BUY_FORM.sign_in, value: mark },
  offer: { name: BUY_FORM.offer },
});

export function moneyShown(signIn: SignInState): MoneyShown | null {
  if (signIn.kind !== "signed_in" || signIn.money === null) {
    return null;
  }
  const { money, sign_in } = signIn;
  const { credits, buy_offers: offers, buy_terms: terms } = money;
  return {
    credits,
    buying: offers.length > 0 ? { offers, terms, form: buyForm(sign_in) } : null,
    refund: refundRowShown(signIn, money),
  };
}

function refundRowShown(account: Account, money: Money): RefundShown | null {
  const { refundable, refunded } = money;
  const { refund } = account.asks;
  const failed = refund === null || refund.stage === "asking" ? null : refund.failed;
  return refundable === null && refunded === null && failed !== "changed"
    ? null
    : {
        says: refundSays(failed, money),
        button: refundable === null ? null : refundShown(account, refundable),
      };
}
