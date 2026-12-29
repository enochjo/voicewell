import type { AccountShown, EndSessionFirst, Group, SignedOut, VoiceInGroup, Whose } from "../wire/front_desk_asks";
import { type AnswerTo, type AskEffect, type Asked, type AskName, asking, UNREACHED } from "./front_desk";
import type { AccountHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import {
  type Account,
  type ChosenVoice,
  type LeadsSignInTo,
  type RowAsk,
  type SignInAt,
  type SignInState,
  signedInTo,
} from "./sign_in";
import { onlyHappensWhile, type SignInHandler, type SignInHandlers, type StepTo } from "./step";

export type SignInAnswers<Name extends AskName> = {
  readonly [Each in Name]: SignInHandler<readonly [answer: Exclude<AnswerTo<Each>, SignedOut> | null]>;
};

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => ({
    to: { ...account, buyNote: null },
    effects: [asking({ kind: "buy", sign_in: account.sign_in, offer })],
  })),
  refund_tapped: signedIn((account) => ({
    to: { ...account, refund: "asking" },
    effects: [asking({ kind: "refund", sign_in: account.sign_in })],
  })),
  delete_account_tapped: signedIn((account) => ({
    to: { ...account, deletion: "asking" },
    effects: [asking({ kind: "delete_account", sign_in: account.sign_in })],
  })),
  voice_tapped: signedIn((account, { voice }) => {
    const { chosenVoice } = account;
    if (chosenVoice?.ask === "asking") {
      return { to: account, effects: [] };
    }
    const again = chosenVoice !== null && isSameVoice(chosenVoice.voice, voice);
    return { to: { ...account, chosenVoice: again ? null : { voice, ask: null } }, effects: [] };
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
    if (name.trim() === "" || account.makingGroup) {
      return { to: account, effects: [] };
    }
    return {
      to: { ...account, makingGroup: true, groupNote: null },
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
  refund: rowAnswered((account, refund) => ({ ...account, refund })),
  delete_account: rowAnswered((account, deletion) => ({ ...account, deletion })),
  say_whose_voice: voiceAnswered(),
  delete_voice: voiceAnswered(),
  remove_member: signedIn((account, answer) =>
    answer === null ? { to: account, effects: [askingAccount(account.sign_in)] } : accountTold(account, answer),
  ),
  make_group: signedIn((account, answer) =>
    answer === null
      ? { to: { ...account, makingGroup: false, groupNote: UNREACHED }, effects: [] }
      : {
          to: { ...account, group: answer.group, makingGroup: false },
          effects: [askingAccount(account.sign_in)],
        },
  ),
};

function signedIn<Told extends readonly unknown[]>(
  then: (account: SignInAt<"signed_in">, ...told: Told) => StepTo<SignInAt<"signed_in">>,
): SignInHandler<Told> {
  return onlyHappensWhile({ signed_in: then });
}

function rowAnswered(standing: (account: SignInAt<"signed_in">, ask: RowAsk) => SignInAt<"signed_in">) {
  return signedIn((account, answer: AccountShown | EndSessionFirst | null) => {
    switch (answer?.kind) {
      case undefined:
        return { to: standing(account, "unreached"), effects: [askingAccount(account.sign_in)] };
      case "end_session_first":
        return { to: standing(account, "hosting"), effects: [] };
      case "account_shown":
        return accountTold(standing(account, null), answer);
    }
  });
}

function askingOfVoice(
  asks: (voice: VoiceInGroup, account: SignInAt<"signed_in">) => Asked<"say_whose_voice" | "delete_voice">,
) {
  return signedIn((account) => {
    if (account.chosenVoice === null) {
      throw new Error("The person asked something of a voice with none chosen");
    }
    const { voice } = account.chosenVoice;
    return {
      to: { ...account, chosenVoice: { voice, ask: "asking" } },
      effects: [asking(asks(voice, account))],
    };
  });
}

function voiceAnswered() {
  return signedIn((account, answer: AccountShown | null) => {
    const { chosenVoice } = account;
    const now = (ask: ChosenVoice["ask"]) => ({
      ...account,
      chosenVoice: chosenVoice === null ? null : { ...chosenVoice, ask },
    });
    return answer === null
      ? { to: now("unreached"), effects: [askingAccount(account.sign_in)] }
      : accountTold(now(null), answer);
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
  return { voice, ask: voice.whose === chosen.voice.whose ? chosen.ask : null };
}

export function accountTold(signIn: LeadsSignInTo<"signed_in">, answer: AccountShown): StepTo<SignInAt<"signed_in">> {
  const { kind, ...told } = answer;
  const before = signIn.kind === "signed_in" ? signIn : null;
  return {
    to: signedInTo(signIn, {
      ...told,
      group: told.groups.find(({ id }) => id === signIn.group?.id) ?? told.groups[0] ?? null,
      chosenVoice: stillChosen(before?.chosenVoice ?? null, told.voices),
      buyNote: null,
      refund: before?.refund ?? null,
      deletion: before?.deletion ?? null,
      makingGroup: before?.makingGroup ?? false,
      groupNote: null,
    }),
    effects: [keeping({ signIn: told.sign_in })],
  };
}

export function askedAgain(signIn: SignInState): StepTo<SignInState> {
  if (signIn.kind !== "signed_in") {
    return { to: signIn, effects: [] };
  }
  const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);
  const { refund, deletion, chosenVoice } = signIn;
  return {
    to: {
      ...signIn,
      refund: unread(refund),
      deletion: unread(deletion),
      chosenVoice: chosenVoice === null ? null : { ...chosenVoice, ask: unread(chosenVoice.ask) },
      groupNote: null,
    },
    effects: [askingAccount(signIn.sign_in)],
  };
}

export function askingAccount(mark: string | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

function refundSays({ refund, refunded }: Account): string | null {
  if (refunded !== null && (refund === null || refund === "unreached")) {
    return `Your last refund, ${refunded}, goes back to the card you paid with. This can take 10 days.`;
  }
  return rowSays(refund, "Asking for your refund.");
}

export function rowSays(ask: RowAsk, whileAsking: string): string | null {
  switch (ask) {
    case null:
      return null;
    case "asking":
      return whileAsking;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return UNREACHED;
  }
}

export interface AccountPanelShown {
  readonly credits: string;
  readonly buys: AccountShown["buy_offers"];
  readonly buyLine: string;
  readonly buyNote: string | null;
  readonly refund: {
    readonly line: string;
    readonly note: string | null;
    readonly button: { readonly says: string; readonly ready: boolean } | null;
  };
  readonly voices: readonly GroupsVoicesShown[];
  readonly deletion: { readonly note: string | null; readonly ready: boolean };
}

export interface ChosenVoiceShown {
  readonly line: string;
  readonly note: string | null;
  readonly claim: string | null;
  readonly ready: boolean;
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
  return { ...CLAIMING[voice.whose], note: rowSays(ask, "One moment."), ready: ask !== "asking" };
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
  const { signIn } = pageIn(page);
  const latest = signIn.kind === "signed_in" ? signIn.receipts[0] : undefined;
  return latest === undefined ? null : receiptShown(latest, time);
}

export function accountShown(page: PageHeld): AccountPanelShown | null {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in") {
    return null;
  }
  const { credits, buy_offers: buys, buyNote, buy_terms, refundable, refund, deletion } = signIn;
  return {
    credits,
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
    voices: voicesShown(signIn),
    deletion: { note: rowSays(deletion, "Deleting your Account."), ready: deletion !== "asking" },
  };
}
