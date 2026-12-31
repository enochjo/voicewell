import type {
  AccountShown,
  EndSessionFirst,
  Group,
  Money,
  SignInMark,
  VoiceInGroup,
  Whose,
} from "../wire/front_desk_asks";
import { type AskEffect, type Asked, asking, UNREACHED } from "./front_desk";
import type { AccountHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import type { Account, ChosenVoice, RowAsk, SignedIn, SignInState } from "./sign_in";
import { askingForSpeechModels, sizeChosen, speechModelsTold } from "./speech_models";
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
  voice_tapped: signedIn((account, { voice }) => {
    const { chosenVoice } = account;
    if (chosenVoice?.ask === "asking") {
      return { signIn: account, effects: [] };
    }
    const again = chosenVoice !== null && isSameVoice(chosenVoice.voice, voice);
    return { signIn: { ...account, chosenVoice: again ? null : { voice, ask: null } }, effects: [] };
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
  refund: rowAnswered("refund"),
  delete_account: rowAnswered("deletion"),
  say_whose_voice: voiceAnswered(),
  delete_voice: voiceAnswered(),
  remove_member: signedIn((account, answer) =>
    answer === null ? { signIn: account, effects: [askingAccount(account.sign_in)] } : accountTold(account, answer),
  ),
  see_speech_models: signedIn(speechModelsTold),
  make_group: signedIn((account, answer) =>
    answer === null
      ? { signIn: { ...account, newGroup: "unreached" }, effects: [] }
      : {
          signIn: { ...account, group: answer.group, newGroup: null },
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

function askingOfVoice(asks: (voice: VoiceInGroup, account: SignedIn) => Asked<"say_whose_voice" | "delete_voice">) {
  return signedIn((account): SignInStep => {
    if (account.chosenVoice === null) {
      throw new Error("The person asked something of a voice with none chosen");
    }
    const { voice } = account.chosenVoice;
    return {
      signIn: { ...account, chosenVoice: { voice, ask: "asking" } },
      effects: [asking(asks(voice, account))],
    };
  });
}

function voiceAnswered() {
  return signedIn((account, answer: AccountShown | null): SignInStep => {
    const { chosenVoice } = account;
    const now = (ask: ChosenVoice["ask"]) => ({
      ...account,
      chosenVoice: chosenVoice === null ? null : { ...chosenVoice, ask },
    });
    return answer === null
      ? { signIn: now("unreached"), effects: [askingAccount(account.sign_in)] }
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

export function accountTold(signIn: SignInState, answer: AccountShown): SignInStep {
  const { groups } = answer;
  const before = signIn.kind === "signed_in" ? signIn : null;
  return {
    signIn: {
      ...answer,
      kind: "signed_in",
      group: groups.find(({ id }) => id === signIn.group?.id) ?? groups[0] ?? null,
      speechModels: signIn.speechModels,
      offered: before?.offered ?? null,
      chosenVoice: stillChosen(before?.chosenVoice ?? null, answer.voices),
      buyNote: null,
      refund: before?.refund ?? null,
      deletion: before?.deletion ?? null,
      newGroup: unread(before?.newGroup ?? null),
    },
    effects: [keeping({ signIn: answer.sign_in }), ...(before === null ? [askingForSpeechModels(answer, 0)] : [])],
  };
}

const unread = (ask: RowAsk) => (ask === "asking" ? ask : null);

export function askedAgain(signIn: SignInState): SignInStep {
  if (signIn.kind !== "signed_in") {
    return { signIn, effects: [] };
  }
  const { refund, deletion, chosenVoice } = signIn;
  return {
    signIn: {
      ...signIn,
      refund: unread(refund),
      deletion: unread(deletion),
      chosenVoice: chosenVoice === null ? null : { ...chosenVoice, ask: unread(chosenVoice.ask) },
      newGroup: unread(signIn.newGroup),
    },
    effects: [askingAccount(signIn.sign_in)],
  };
}

export function askingAccount(mark: SignInMark | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

function refundSays(refund: RowAsk, { refunded }: Money): string | null {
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
  readonly money: MoneyShown | null;
  readonly voicesLine: string;
  readonly voices: readonly GroupsVoicesShown[];
  readonly deletion: { readonly line: string; readonly note: string | null; readonly ready: boolean } | null;
}

export interface MoneyShown {
  readonly credits: string;
  readonly buys: Money["buy_offers"];
  readonly buyLine: string;
  readonly buyNote: string | null;
  readonly refund: {
    readonly line: string;
    readonly note: string | null;
    readonly button: { readonly says: string; readonly ready: boolean } | null;
  };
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
  nobodys: { line: "Say it's yours, and deleting your Account deletes it too.", claim: "This is my voice" },
  yours: { line: "Deleting your Account deletes it too.", claim: "This isn't my voice" },
  someones: { line: "Someone else said this is their voice.", claim: null },
};

const NOBODY_ELSES = { line: "Your Group won't know this voice any more.", claim: null } as const;

function chosenShown({ voice, ask }: ChosenVoice, members: Account["members"]): ChosenVoiceShown {
  return {
    ...(members === null ? NOBODY_ELSES : CLAIMING[voice.whose]),
    note: rowSays(ask, "One moment."),
    ready: ask !== "asking",
  };
}

function voicesShown({ groups, voices, chosenVoice, members }: Account): readonly GroupsVoicesShown[] {
  return groups
    .map((group) => ({
      group,
      voices: voices
        .filter((voice) => voice.group === group.id)
        .map((voice) => ({
          voice,
          chosen:
            chosenVoice !== null && isSameVoice(chosenVoice.voice, voice) ? chosenShown(chosenVoice, members) : null,
        })),
    }))
    .filter((shown) => shown.voices.length > 0);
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
  const { money, members, deletion } = signIn;
  const mayClaim = members !== null;
  return {
    money: money === null ? null : moneyShown(money, signIn),
    voicesLine: `Your Groups know these people by voice. Tap one ${mayClaim ? "to say it's you, or " : ""}to delete it for good.`,
    voices: voicesShown(signIn),
    deletion: mayClaim
      ? { line: deletingDoes(money), note: rowSays(deletion, "Deleting your Account."), ready: deletion !== "asking" }
      : null,
  };
}

function deletingDoes(money: Money | null): string {
  const refundable = money?.refundable ?? null;
  const refunds = refundable === null ? "" : ` Your remaining ${refundable} will be refunded to your card.`;
  return `Your account and personal information will be deleted.${refunds} This can't be undone.`;
}

function moneyShown(money: Money, { buyNote, refund }: Account): MoneyShown {
  const { credits, buy_offers: buys, buy_terms, refundable } = money;
  return {
    credits,
    buys,
    buyLine: buys.length === 0 ? "Buying Credits isn't open to your Account yet." : `Buy Credits. ${buy_terms}`,
    buyNote,
    refund: {
      line:
        refundable === null
          ? "You have no purchased Credits to refund."
          : `${refundable} goes back to your card. This can't be undone.`,
      note: refundSays(refund, money),
      button: refundable === null ? null : { says: `Refund ${refundable}`, ready: refund !== "asking" },
    },
  };
}
