import type { AccountShown, EndSessionFirst } from "../world/front_desk_asks";
import { type AskEffect, asking, unreached } from "./front_desk";
import type { AccountHappening } from "./happening";
import { keeping } from "./kept";
import type { Account, RowAsk, SignInState } from "./sign_in";
import type { SignInAnswers, SignInHandlers, SignInStep } from "./step";

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => ({
    signIn: { ...account, buyNote: null },
    effects: [asking({ kind: "buy", sign_in: account.sign_in, offer })],
  })),
  refund_tapped: signedIn((account) => ({
    signIn: { ...account, refund: "asking" },
    effects: [asking({ kind: "refund", sign_in: account.sign_in })],
  })),
  delete_account_tapped: signedIn((account) => ({
    signIn: { ...account, deletion: "asking" },
    effects: [asking({ kind: "delete_account", sign_in: account.sign_in })],
  })),
  group_chosen: signedIn((account, { group }) => ({ signIn: { ...account, group }, effects: [] })),
  group_named: signedIn((account, { name }) => {
    const named = name.trim();
    if (named === "" || account.makingGroup) {
      return { signIn: account, effects: [] };
    }
    return {
      signIn: { ...account, makingGroup: true, groupNote: null },
      effects: [asking({ kind: "make_group", sign_in: account.sign_in, name: named })],
    };
  }),
};

export const accountAnswers: SignInAnswers<"buy" | "refund" | "delete_account" | "remove_member" | "make_group"> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { signIn: { ...account, buyNote: "Buying couldn't start. Try again." }, effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  refund: rowAnswered("refund"),
  delete_account: rowAnswered("deletion"),
  remove_member: signedIn((account, answer) =>
    answer === null ? { signIn: account, effects: [askingAccount(account.sign_in)] } : accountTold(account, answer),
  ),
  make_group: signedIn((account, answer) => {
    if (answer === null) {
      return { signIn: { ...account, makingGroup: false, groupNote: unreached }, effects: [] };
    }
    const { group } = answer;
    return { signIn: { ...account, groups: [...account.groups, group], group, makingGroup: false }, effects: [] };
  }),
};

type SignedInAs = Extract<SignInState, { readonly kind: "signed_in" }>;

function signedIn<Rest extends readonly unknown[]>(
  then: (account: SignedInAs, ...rest: Rest) => SignInStep,
): (signIn: SignInState, ...rest: Rest) => SignInStep {
  return (signIn, ...rest) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The page got what comes only while signed in while ${signIn.kind}`);
    }
    return then(signIn, ...rest);
  };
}

function rowAnswered(row: "refund" | "deletion") {
  return signedIn((account, answer: AccountShown | EndSessionFirst | null): SignInStep => {
    switch (answer?.kind) {
      case undefined:
        return { signIn: { ...account, [row]: "unreached" }, effects: [askingAccount(account.sign_in)] };
      case "end_session_first":
        return { signIn: { ...account, [row]: "hosting" }, effects: [] };
      case "account_shown":
        return accountTold({ ...account, [row]: null }, answer);
    }
  });
}

export function accountTold(signIn: SignInState, answer: AccountShown): SignInStep {
  const { groups } = answer;
  const before = signIn.kind === "signed_in" ? signIn : null;
  return {
    signIn: {
      ...answer,
      kind: "signed_in",
      group: groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null,
      buyNote: null,
      refund: before?.refund ?? null,
      deletion: before?.deletion ?? null,
      makingGroup: before?.makingGroup ?? false,
      groupNote: null,
    },
    effects: [keeping({ signIn: answer.sign_in })],
  };
}

export function askedAgain(signIn: SignInState): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);
  return {
    signIn: { ...signIn, refund: unread(signIn.refund), deletion: unread(signIn.deletion) },
    effects: [askingAccount(signIn.sign_in)],
  };
}

export function askingAccount(mark: string | null, after = 0): AskEffect {
  return asking({ kind: "see_account", sign_in: mark }, after);
}

function refundSays({ refund, refunded }: Account): string | null {
  if (refunded !== null && (refund === null || refund === "unreached")) {
    return `Your last refund, ${refunded}, goes back to the card you paid with. This can take 10 days.`;
  }
  return rowSays(refund, "Asking for your refund.");
}

export function rowSays(ask: RowAsk, asking: string): string | null {
  switch (ask) {
    case null:
      return null;
    case "asking":
      return asking;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return unreached;
  }
}

export interface AccountPanelShown {
  readonly credits: string;
  readonly receipts: AccountShown["receipts"];
  readonly buys: AccountShown["buy_offers"];
  readonly buyLine: string;
  readonly buyNote: string | null;
  readonly refund: {
    readonly line: string;
    readonly note: string | null;
    readonly button: { readonly says: string; readonly ready: boolean } | null;
  };
  readonly deletion: { readonly note: string | null; readonly ready: boolean };
}

export function accountShown(signIn: SignInState): AccountPanelShown | null {
  if (signIn.kind !== "signed_in") {
    return null;
  }
  const { credits, receipts, buy_offers: buys, buyNote, buy_terms, refundable, refund, deletion } = signIn;
  return {
    credits,
    receipts,
    buys,
    buyLine: buys.length === 0 ? "Buying Credits isn't open to your Account yet." : `Buy Credits. ${buy_terms}`,
    buyNote,
    refund: {
      line:
        refundable === null
          ? "You have no unused bought Credits to refund. Gifts are never refunded."
          : `${refundable} goes back to your card. Gifts are never refunded. This can't be undone.`,
      note: refundSays(signIn),
      button: refundable === null ? null : { says: `Refund ${refundable}`, ready: refund !== "asking" },
    },
    deletion: { note: rowSays(deletion, "Deleting your Account."), ready: deletion !== "asking" },
  };
}
