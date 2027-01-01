import { accountShown, type DeletionShown, latestReceiptShown, type MoneyShown, type RefundShown } from "./account";
import type { PageHeld } from "./held";
import type { ReceiptShown, TimeShown } from "./receipt";
import { rememberedShown } from "./remembered";
import type { NameShown } from "./removal";

export type AccountRowShown =
  | { readonly name: "credits"; readonly money: MoneyShown }
  | { readonly name: "receipt"; readonly receipt: ReceiptShown }
  | { readonly name: "refund"; readonly refund: RefundShown }
  | { readonly name: "sign_out" }
  | { readonly name: "remembered"; readonly people: readonly NameShown[] }
  | { readonly name: "delete_account"; readonly deletion: DeletionShown };

type Card = readonly AccountRowShown[];

export function accountRowsShown(page: PageHeld, time: TimeShown): readonly Card[] | null {
  const account = accountShown(page);
  if (account === null) {
    return null;
  }
  const { money, deletion } = account;
  const receipt = latestReceiptShown(page, time);
  const people = rememberedShown(page);
  const ofMoney: Card =
    money === null
      ? []
      : [
          { name: "credits", money },
          ...(receipt === null ? [] : [{ name: "receipt", receipt } as const]),
          ...(money.refund === null ? [] : [{ name: "refund", refund: money.refund } as const]),
        ];
  const ofTheirs: Card = [
    { name: "sign_out" },
    ...(people.length === 0 ? [] : [{ name: "remembered", people } as const]),
    ...(deletion === null ? [] : [{ name: "delete_account", deletion } as const]),
  ];
  return [ofMoney, ofTheirs].filter((card) => card.length > 0);
}
