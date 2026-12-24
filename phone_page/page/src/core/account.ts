// The Account the page is signed in to: its Credits, buying and refunding them, its Groups, deleting it, and what it says.
import type { AccountShown as AccountTold, EndSessionFirst, Group } from "../world/front_desk_asks";
import { type AskEffect, asking, unreached } from "./front_desk";
import { keeping } from "./kept";
import type { SignIn, SignInAnswers, SignInHandlers, SignInStep } from "./sign_in";

/** The Account the page is signed in to, as the Front desk last told of it, and how the page's asks about it go. */
export interface Account extends Omit<AccountTold, "kind"> {
  // The Group Start starts a session for, or null while it has none.
  readonly group: Group | null;
  // Why the last Buy didn't open Stripe's Checkout page.
  readonly buyNote: string | null;
  readonly refund: RowAsk;
  readonly deletion: RowAsk;
  readonly makingGroup: boolean;
  // Why the last Group wasn't made.
  readonly groupNote: string | null;
}

// How the last ask to refund, or to delete the Account, goes: on its way, refused as the Account is `hosting`, or
// `unreached`. Null for none made, or done.
type RowAsk = "asking" | "hosting" | "unreached" | null;

/** Something that happened to the Account the page is signed in to. */
export type AccountHappening =
  // The person tapped Buy on the offer at the place `offer` among those shown.
  | { readonly kind: "buy_tapped"; readonly offer: number }
  | { readonly kind: "refund_tapped" }
  // The person tapped Delete my Account, having read what deleting does.
  | { readonly kind: "delete_account_tapped" }
  | GroupChosen
  // The person asked, on Start, for a new Group called `name`, as typed.
  | { readonly kind: "group_named"; readonly name: string };

/** The person chose `group` on Start. */
export interface GroupChosen {
  readonly kind: "group_chosen";
  readonly group: Group;
}

/** What the page does on each. */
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
    // No Group ever goes, so a second tap must not make a second one.
    if (named === "" || account.makingGroup) {
      return { signIn: account, effects: [] };
    }
    return {
      signIn: { ...account, makingGroup: true, groupNote: null },
      effects: [asking({ kind: "make_group", sign_in: account.sign_in, name: named })],
    };
  }),
};

/** What the page does on each answer. */
export const accountAnswers: SignInAnswers<"buy" | "refund" | "delete_account" | "make_group"> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { signIn: { ...account, buyNote: "Buying couldn't start. Try again." }, effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  refund: rowAnswered("refund"),
  delete_account: rowAnswered("deletion"),
  make_group: signedIn((account, answer) => {
    if (answer === null) {
      return { signIn: { ...account, makingGroup: false, groupNote: unreached }, effects: [] };
    }
    const { group } = answer;
    return { signIn: { ...account, groups: [...account.groups, group], group, makingGroup: false }, effects: [] };
  }),
};

// The Account while it is what the page's sign-in holds.
type SignedInAs = Extract<SignIn, { readonly kind: "signed_in" }>;

// `then`, for what comes only while signed in: any other time it is a bug.
function signedIn<Rest extends readonly unknown[]>(
  then: (account: SignedInAs, ...rest: Rest) => SignInStep,
): (signIn: SignIn, ...rest: Rest) => SignInStep {
  return (signIn, ...rest) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The page got what comes only while signed in while ${signIn.kind}`);
    }
    return then(signIn, ...rest);
  };
}

// The Front desk's answer to the ask `row` made. One with no answer may have been done all the same, which the Account tells.
function rowAnswered(row: "refund" | "deletion") {
  return signedIn((account, answer: AccountTold | EndSessionFirst | null): SignInStep => {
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

/** The page's sign-in once the Front desk has told of the Account in `answer`: what else it held as `signIn` stays. */
export function accountTold(signIn: SignIn, answer: AccountTold): SignInStep {
  const { groups } = answer;
  const before = signIn.kind === "signed_in" ? signIn : null;
  return {
    signIn: {
      ...answer,
      kind: "signed_in",
      // The Group last started for, while the Account still has it, else its first, if any.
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

/** The Account asked for again, as its person opens what it fills, or as its last session is over. By now they have read how
 * the last asks went, unless one is still on its way. Signed in to none, nothing is asked. */
export function askedAgain(signIn: SignIn): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);
  return {
    signIn: { ...signIn, refund: unread(signIn.refund), deletion: unread(signIn.deletion) },
    effects: [askingAccount(signIn.sign_in)],
  };
}

/** Asking the Front desk in `after` seconds for the Account signed in to with `mark`, null for none. */
export function askingAccount(mark: string | null, after = 0): AskEffect {
  return asking({ kind: "see_account", sign_in: mark }, after);
}

// What Refund says of how its last ask went.
function refundSays({ refund, refunded }: Account): string | null {
  // An ask that got no answer may have been made all the same.
  if (refunded !== null && (refund === null || refund === "unreached")) {
    return `Your last refund, ${refunded}, goes back to the card you paid with. This can take 10 days.`;
  }
  return rowSays(refund, "Asking for your refund.");
}

// What a row says of its `ask`: `asking` while it is on its way.
function rowSays(ask: RowAsk, asking: string): string | null {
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

/** What the page shows of the Account it is signed in to. */
export interface AccountShown {
  readonly credits: string;
  readonly receipts: AccountTold["receipts"];
  readonly buys: AccountTold["buy_offers"];
  // What is taken from a payment.
  readonly buyLine: string;
  // How buying went.
  readonly buyNote: string | null;
  readonly refund: {
    // What would be paid back.
    readonly line: string;
    // How the last refund went.
    readonly note: string | null;
    // Null with nothing to refund.
    readonly button: { readonly says: string; readonly ready: boolean } | null;
  };
  // How deleting the Account went, and whether it can be asked for.
  readonly deletion: { readonly note: string | null; readonly ready: boolean };
}

/** @public What the page shows of the Account it is signed in to, or null while `signIn` is signed in to none. */
export function accountShown(signIn: SignIn): AccountShown | null {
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
