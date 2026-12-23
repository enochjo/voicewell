// The Account the page is signed in to: its Credits, buying and refunding them, its Groups, deleting it, and what it says.
import {
  buyOfferHeader,
  groupNameHeader,
  type RefundOrDeleteAnswer,
  type SignedIn,
  type SignInState,
  signInHeader,
} from "../world/phone_link";
import {
  type AnswerHandlers,
  ASKED_AGAIN_AFTER,
  type AskEffect,
  asking,
  stillUnreached,
  unreached,
} from "./front_desk";
import type { GroupShown } from "./place";
import type { Receipt } from "./receipt";
import type { SignIn, SignInHandlers, SignInStep } from "./sign_in";

/** The Account the page is signed in to, by its sign-in mark. */
export interface Account {
  readonly mark: string;
  // Its Credits, in words.
  readonly credits: string;
  // What Refund would pay back, in words, or null for nothing.
  readonly refundable: string | null;
  // What was refunded since it last bought Credits, in words, or null for nothing.
  readonly refunded: string | null;
  // Those of the sessions it hosted, newest first.
  readonly receipts: readonly Receipt[];
  // The offers Buy makes, and what is taken from a payment before it becomes Credits, in words.
  readonly buys: SignedIn["buy_offers"];
  readonly buyTerms: string;
  // Why the last Buy didn't open Stripe's Checkout page.
  readonly buyNote: string | null;
  readonly refund: RowAsk;
  readonly deletion: RowAsk;
  // Its Groups, null until the Front desk has said which they are.
  readonly groups: readonly GroupShown[] | null;
  // The Group Start starts a session for, or null while it has none.
  readonly group: GroupShown | null;
  readonly makingGroup: boolean;
  // Why the last ask about Groups failed.
  readonly groupsNote: string | null;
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
  readonly group: GroupShown;
}

/** What the page does on each. */
export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => ({
    signIn: { ...account, buyNote: null },
    effects: [asking("buy", { [signInHeader]: account.mark, [buyOfferHeader]: String(offer) })],
  })),
  refund_tapped: signedIn((account) => ({
    signIn: { ...account, refund: "asking" },
    effects: [asking("refund", { [signInHeader]: account.mark })],
  })),
  delete_account_tapped: signedIn((account) => ({
    signIn: { ...account, deletion: "asking" },
    effects: [asking("delete_account", { [signInHeader]: account.mark })],
  })),
  group_chosen: signedIn((account, { group }) => ({ signIn: { ...account, group }, effects: [] })),
  group_named: signedIn((account, { name }) => {
    const named = name.trim();
    // No Group ever goes, so a second tap must not make a second one.
    if (named === "" || account.makingGroup) {
      return { signIn: account, effects: [] };
    }
    const headers = { [signInHeader]: account.mark, [groupNameHeader]: encodeURIComponent(named) };
    return {
      signIn: { ...account, makingGroup: true, groupsNote: null },
      effects: [asking("make_group", headers)],
    };
  }),
};

/** What the page does on each answer. */
export const accountAnswers: AnswerHandlers<
  "buy" | "refund" | "delete_account" | "groups" | "make_group",
  SignIn,
  SignInStep
> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { signIn: { ...account, buyNote: "Buying couldn't start. Try again." }, effects: [{ kind: "close_checkout" }] }
      : { signIn: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  refund: rowAnswered("refund"),
  delete_account: rowAnswered("deletion"),
  groups: signedIn((account, answer) => {
    if (answer === null) {
      // Once known, the Groups stay as last listed.
      return account.groups !== null
        ? { signIn: account, effects: [] }
        : {
            signIn: { ...account, groupsNote: stillUnreached },
            effects: [askingGroups(account.mark, ASKED_AGAIN_AFTER)],
          };
    }
    const groups = answer.ids.map((id, at) => ({ id, name: answer.names[at] as string }));
    // The Group last started for, while the Account still has it, else its first, if any.
    const group = groups.find(({ id }) => id === account.group?.id) ?? groups[0] ?? null;
    return { signIn: { ...account, groups, group, groupsNote: null }, effects: [] };
  }),
  make_group: signedIn((account, answer) => {
    if (answer === null) {
      return { signIn: { ...account, makingGroup: false, groupsNote: unreached }, effects: [] };
    }
    const group = { id: answer.group, name: answer.name };
    const groups = [...(account.groups ?? []), group];
    return { signIn: { ...account, groups, group, makingGroup: false, groupsNote: null }, effects: [] };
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
  return signedIn((account, answer: RefundOrDeleteAnswer | null): SignInStep => {
    switch (answer?.kind) {
      case undefined:
        return { signIn: { ...account, [row]: "unreached" }, effects: [askingAccount(account.mark)] };
      case "end_session_first":
        return { signIn: { ...account, [row]: "hosting" }, effects: [] };
      case "signed_in":
      case "signed_out":
        return accountTold({ ...account, [row]: null }, answer);
    }
  });
}

/** The page's sign-in once the Front desk has told how it stands, in `answer`: what else it held as `signIn` stays. */
export function accountTold(signIn: SignIn, answer: SignInState): SignInStep {
  if (answer.kind === "signed_out") {
    return {
      signIn: { kind: "signed_out", googleClientId: answer.google_client_id },
      effects: [{ kind: "keep_sign_in", mark: null }],
    };
  }
  const before = signIn.kind === "signed_in" ? signIn : null;
  const groups = before?.groups ?? null;
  return {
    signIn: {
      kind: "signed_in",
      mark: answer.mark,
      credits: answer.credits,
      refundable: answer.refundable,
      refunded: answer.refunded,
      receipts: answer.receipts,
      buys: answer.buy_offers,
      buyTerms: answer.buy_terms,
      buyNote: null,
      refund: before?.refund ?? null,
      deletion: before?.deletion ?? null,
      groups,
      group: before?.group ?? (signIn.kind === "checking" ? signIn.group : null),
      makingGroup: before?.makingGroup ?? false,
      groupsNote: before?.groupsNote ?? null,
    },
    effects: [
      { kind: "keep_sign_in", mark: answer.mark },
      // Asked once, and again as the Group is tapped on Start.
      ...(groups === null ? [askingGroups(answer.mark)] : []),
    ],
  };
}

/** The Account, or its Groups alone, asked for again, as its person `opened` it, or the `groups`, or as its last session is
 * `over`. Signed in to none, nothing is. */
export function askedAgain(signIn: SignIn, why: "opened" | "groups" | "over"): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  switch (why) {
    case "opened": {
      // How the last asks went has been read by now, unless one is still on its way.
      const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);
      return {
        signIn: { ...signIn, refund: unread(signIn.refund), deletion: unread(signIn.deletion) },
        effects: [askingAccount(signIn.mark)],
      };
    }
    // Until the Groups are first known, the page is asking for them already.
    case "groups":
      return { signIn, effects: signIn.groups === null ? [] : [askingGroups(signIn.mark)] };
    case "over":
      return { signIn, effects: [askingAccount(signIn.mark)] };
  }
}

/** Asking the Front desk in `after` seconds for the Account signed in to with `mark`, null for none. */
export function askingAccount(mark: string | null, after = 0): AskEffect<"account"> {
  return asking("account", mark === null ? {} : { [signInHeader]: mark }, after);
}

function askingGroups(mark: string, after = 0): AskEffect<"groups"> {
  return asking("groups", { [signInHeader]: mark }, after);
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
  readonly receipts: readonly Receipt[];
  readonly buys: SignedIn["buy_offers"];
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
  const { credits, receipts, buys, buyNote, buyTerms, refundable, refund, deletion } = signIn;
  return {
    credits,
    receipts,
    buys,
    buyLine: buys.length === 0 ? "Buying Credits isn't open to your Account yet." : `Buy Credits. ${buyTerms}`,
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
