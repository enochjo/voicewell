import type { AccountShown, Group, SignedOut, SignInMark, VoiceInGroup, Whose } from "../wire/front_desk_asks";
import { type AnswerTo, type AskEffect, type Asked, type AskName, asking } from "./front_desk";
import type { AccountHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { standing } from "./machine";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import {
  type AskShown,
  askShown,
  CANT_BE_UNDONE,
  isAsking,
  type RowAsk,
  rowAsked,
  rowHosting,
  rowRead,
  rowSettled,
  rowUnreached,
} from "./row_ask";
import {
  type Account,
  accountIn,
  type ChosenVoice,
  type LeadsSignInTo,
  type SignInAt,
  signedInTo,
  voiceChosen,
} from "./sign_in";
import { mayComeLateWhile, onlyHappensWhile, type SignInHandler, type SignInHandlers, type StepTo } from "./step";

export type SignInAnswers<Name extends AskName> = {
  readonly [Each in Name]: SignInHandler<readonly [answer: Exclude<AnswerTo<Each>, SignedOut> | null]>;
};

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => ({
    to: { ...account, buyNote: null },
    effects: [{ kind: "begin_checkout" }, asking({ kind: "buy", sign_in: account.sign_in, offer })],
  })),
  refund_tapped: signedIn((account) => {
    const refund = rowAsked(account.refund);
    return refund === null
      ? { to: account, effects: [] }
      : { to: { ...account, refund }, effects: [asking({ kind: "refund", sign_in: account.sign_in })] };
  }),
  delete_account_tapped: signedIn((account) => {
    const deletion = rowAsked(account.deletion);
    return deletion === null
      ? { to: account, effects: [] }
      : { to: { ...account, deletion }, effects: [asking({ kind: "delete_account", sign_in: account.sign_in })] };
  }),
  voice_tapped: signedIn((account, { voice }) => {
    const { chosenVoice } = account;
    if (chosenVoice === null) {
      return { to: voiceChosen(account, voice), effects: [] };
    }
    if (isAsking(chosenVoice.ask)) {
      return { to: account, effects: [] };
    }
    const again = isSameVoice(chosenVoice.voice, voice);
    return { to: again ? { ...account, chosenVoice: null } : voiceChosen(account, voice), effects: [] };
  }),
  whose_voice_tapped: askingOfVoice((voice, { sign_in }) => ({
    kind: "say_whose_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
    mine: voice.whose !== "yours",
  })),
  delete_voice_tapped: askingOfVoice((voice, { sign_in }) => ({
    kind: "delete_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
  })),
  group_chosen: signedIn((account, { group }) => ({ to: { ...account, group }, effects: [] })),
  group_named: signedIn((account, { name }) => {
    const newGroup = rowAsked(account.newGroup);
    return name.trim() === "" || newGroup === null
      ? { to: account, effects: [] }
      : {
          to: { ...account, newGroup },
          effects: [asking({ kind: "make_group", sign_in: account.sign_in, name })],
        };
  }),
};

export const accountAnswers: SignInAnswers<
  "buy" | "refund" | "delete_account" | "remove_member" | "say_whose_voice" | "delete_voice" | "make_group"
> = {
  buy: signedIn((account, answer) =>
    answer === null
      ? { to: { ...account, buyNote: "Buying couldn't start. Try again." }, effects: [{ kind: "close_checkout" }] }
      : { to: account, effects: [{ kind: "open_checkout", address: answer.address }] },
  ),
  refund: signedIn((account, answer) => {
    const { refund } = account;
    switch (answer?.kind) {
      case undefined:
        return {
          to: { ...account, refund: rowUnreached(refund) },
          effects: [askingAccount(account.sign_in)],
        };
      case "end_session_first":
        return { to: { ...account, refund: rowHosting(standing(refund, "asking")) }, effects: [] };
      case "account_shown":
        return accountTold({ ...account, refund: rowSettled(refund) }, answer);
    }
  }),
  delete_account: signedIn((account, answer) => {
    const { deletion } = account;
    return answer === null
      ? { to: { ...account, deletion: rowUnreached(deletion) }, effects: [askingAccount(account.sign_in)] }
      : { to: { ...account, deletion: rowHosting(standing(deletion, "asking")) }, effects: [] };
  }),
  say_whose_voice: voiceAnswered(),
  delete_voice: voiceAnswered(),
  remove_member: signedIn((account, answer) =>
    answer === null ? { to: account, effects: [askingAccount(account.sign_in)] } : accountTold(account, answer),
  ),
  make_group: signedIn((account, answer) =>
    answer === null
      ? { to: { ...account, newGroup: rowUnreached(account.newGroup) }, effects: [] }
      : {
          to: { ...account, group: answer.group, newGroup: rowSettled(account.newGroup) },
          effects: [askingAccount(account.sign_in)],
        },
  ),
};

function signedIn<Told extends readonly unknown[]>(
  then: (account: SignInAt<"signed_in">, ...told: Told) => StepTo<SignInAt<"signed_in">>,
): SignInHandler<Told> {
  return onlyHappensWhile({ signed_in: then });
}

function askingOfVoice(
  asks: (voice: VoiceInGroup, account: SignInAt<"signed_in">) => Asked<"say_whose_voice" | "delete_voice">,
) {
  return signedIn((account) => {
    if (account.chosenVoice === null) {
      throw new Error("The person asked something of a voice with none chosen");
    }
    const { voice } = account.chosenVoice;
    const ask = rowAsked(account.chosenVoice.ask);
    return ask === null
      ? { to: account, effects: [] }
      : { to: { ...account, chosenVoice: { voice, ask } }, effects: [asking(asks(voice, account))] };
  });
}

function voiceAnswered() {
  return signedIn((account, answer: AccountShown | null) => {
    const { chosenVoice } = account;
    const now = (moves: (ask: RowAsk) => RowAsk) =>
      chosenVoice === null ? null : { ...chosenVoice, ask: moves(chosenVoice.ask) };
    return answer === null
      ? { to: { ...account, chosenVoice: now(rowUnreached) }, effects: [askingAccount(account.sign_in)] }
      : accountTold({ ...account, chosenVoice: now(rowSettled) }, answer);
  });
}

function isSameVoice(one: VoiceInGroup, other: VoiceInGroup): boolean {
  return one.group === other.group && one.id === other.id;
}

function stillChosen(chosen: ChosenVoice | null, voices: readonly VoiceInGroup[]): ChosenVoice | null {
  const voice = chosen === null ? undefined : voices.find((one) => isSameVoice(one, chosen.voice));
  if (chosen === null || voice === undefined) {
    return null;
  }
  return { voice, ask: voice.whose === chosen.voice.whose ? chosen.ask : rowSettled(chosen.ask) };
}

export function accountTold(signIn: LeadsSignInTo<"signed_in">, answer: AccountShown): StepTo<SignInAt<"signed_in">> {
  const { kind, ...told } = answer;
  const before = accountIn(signIn);
  return {
    to: signedInTo(signIn, {
      ...told,
      group: told.groups.find(({ id }) => id === signIn.group?.id) ?? told.groups[0] ?? null,
      chosenVoice: stillChosen(before?.chosenVoice ?? null, told.voices),
      buyNote: null,
    }),
    effects: [keeping({ signIn: told.sign_in })],
  };
}

export const askedAgain: SignInHandler<readonly []> = mayComeLateWhile({
  signed_in: (account) => {
    const { refund, deletion, chosenVoice, newGroup } = account;
    return {
      to: {
        ...account,
        refund: rowRead(refund),
        deletion: rowRead(deletion),
        chosenVoice: chosenVoice === null ? null : { ...chosenVoice, ask: rowRead(chosenVoice.ask) },
        newGroup: rowRead(newGroup),
      },
      effects: [askingAccount(account.sign_in)],
    };
  },
});

export function askingAccount(mark: SignInMark | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

function refundAskShown({ refund, refunded }: Account): AskShown {
  const asked = askShown(refund, "Asking for your refund.");
  switch (refund.kind) {
    case "idle":
    case "unreached":
      return refunded === null
        ? asked
        : {
            kind: "ready",
            note: `Your last refund, ${refunded}, goes back to the card you paid with. This can take 10 days.`,
          };
    case "asking":
    case "hosting":
      return asked;
  }
}

export interface AccountPanelShown {
  readonly credits: string;
  readonly buys: AccountShown["buy_offers"];
  readonly buyLine: string;
  readonly buyNote: string | null;
  readonly refund: {
    readonly line: string;
    readonly button: string | null;
    readonly ask: AskShown;
  };
  readonly voices: readonly GroupsVoicesShown[];
  readonly deletion: { readonly line: string; readonly ask: AskShown };
}

export interface ChosenVoiceShown {
  readonly line: string;
  readonly claim: string | null;
  readonly ask: AskShown;
}

interface GroupsVoicesShown {
  readonly group: Group;
  readonly voices: readonly { readonly voice: VoiceInGroup; readonly chosen: ChosenVoiceShown | null }[];
}

const CLAIMING: Readonly<Record<Whose, { readonly line: string; readonly claim: string | null }>> = {
  nobodys: { line: "If it's yours, say so, and deleting your Account deletes it too.", claim: "This is my voice" },
  yours: { line: "This is your voice. Deleting your Account deletes it too.", claim: "This isn't my voice" },
  someones: { line: "Someone else said this is their voice.", claim: null },
};

function chosenShown({ voice, ask }: ChosenVoice): ChosenVoiceShown {
  return { ...CLAIMING[voice.whose], ask: askShown(ask, "One moment.") };
}

function voicesShown({ groups, voices, chosenVoice }: Account): readonly GroupsVoicesShown[] {
  return groups
    .map((group) => ({
      group,
      voices: voices
        .filter((voice) => voice.group === group.id)
        .map((voice) => ({
          voice,
          chosen: chosenVoice !== null && isSameVoice(chosenVoice.voice, voice) ? chosenShown(chosenVoice) : null,
        })),
    }))
    .filter((shown) => shown.voices.length > 0);
}

export function latestReceiptShown(page: PageHeld, time: TimeShown): ReceiptShown | null {
  const latest = accountIn(pageIn(page).signIn)?.receipts[0];
  return latest === undefined ? null : receiptShown(latest, time);
}

const GIFTS_STAY = "Gifts are never refunded.";

const DELETING_DOES = `Your bought Credits go back to your card. Voices you said are yours go too, and so do Groups with no other Member. Delete any other voice under Voices first. Records of payments and sessions stay, with the Group's name but not yours. ${CANT_BE_UNDONE}`;

export function accountShown(page: PageHeld): AccountPanelShown | null {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return null;
  }
  const { credits, buy_offers: buys, buyNote, buy_terms, refundable, deletion } = account;
  return {
    credits,
    buys,
    buyLine: buys.length === 0 ? "Buying Credits isn't open to your Account yet." : `Buy Credits. ${buy_terms}`,
    buyNote,
    refund: {
      line:
        refundable === null
          ? `You have no unused bought Credits to refund. ${GIFTS_STAY}`
          : `${refundable} goes back to your card. ${GIFTS_STAY} ${CANT_BE_UNDONE}`,
      button: refundable === null ? null : `Refund ${refundable}`,
      ask: refundAskShown(account),
    },
    voices: voicesShown(account),
    deletion: { line: DELETING_DOES, ask: askShown(deletion, "Deleting your Account.") },
  };
}
