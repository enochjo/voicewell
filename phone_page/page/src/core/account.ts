import type { AccountShown, Group, SignedOut, SignInMark, VoiceInGroup, Whose } from "../wire/front_desk_asks";
import { buyingAsked, buyingFailed, buyingOffered, buyingRead, buyingSays } from "./buying";
import { type AnswerTo, type AskEffect, type Asked, type AskName, asking } from "./front_desk";
import type { AccountHappening, AccountRow } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping } from "./kept";
import { changes, type StepTo, standing, stays } from "./machine";
import { rowOpen } from "./place";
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
  rowStill,
  rowTurnedTo,
  rowUnreached,
} from "./row_ask";
import { type Account, accountIn, type SignInAt, signedInTo, voiceChosen } from "./sign_in";
import { mayComeLateWhile, onlyHappensWhile, type SignInHandler, type SignInHandlers, type SignInTapped } from "./step";

export type SignInAnswers<Name extends AskName> = {
  readonly [Each in Name]: SignInHandler<readonly [answer: Exclude<AnswerTo<Each>, SignedOut> | null]>;
};

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => {
    const { buying, sign_in } = account;
    switch (buying.kind) {
      case "idle":
      case "failed":
        return changes(account, { buying: buyingAsked(buying, asking({ kind: "buy", sign_in, offer })) }, []);
      case "asking":
        return stays(account, []);
    }
  }),
  refund_tapped: signedIn((account) => {
    const refund = rowAsked(account.refund, asking({ kind: "refund", sign_in: account.sign_in }));
    return refund === null ? stays(account, []) : changes(account, { refund }, []);
  }),
  delete_account_tapped: signedIn((account) => {
    const deletion = rowAsked(account.deletion, asking({ kind: "delete_account", sign_in: account.sign_in }));
    return deletion === null ? stays(account, []) : changes(account, { deletion }, []);
  }),
  voice_tapped: signedIn((account, { voice }) => {
    const { chosenVoice } = account;
    if (chosenVoice === null) {
      return voiceChosen(account, voice);
    }
    if (isAsking(chosenVoice)) {
      return stays(account, []);
    }
    return isSameVoice(chosenVoice.row.of, voice)
      ? changes(account, { chosenVoice: null }, [])
      : voiceChosen(account, voice);
  }),
  whose_voice_tapped: askingOfVoice((voice, { sign_in }) => ({
    kind: "say_whose_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
    mine: !isYours(voice.whose),
  })),
  delete_voice_tapped: askingOfVoice((voice, { sign_in }) => ({
    kind: "delete_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
  })),
  group_chosen: signedIn((account, { group }) => changes(account, { group }, [])),
  group_named: signedIn((account, { name }) => {
    const ask = asking({ kind: "make_group", sign_in: account.sign_in, name });
    const newGroup = name.trim() === "" ? null : rowAsked(account.newGroup, ask);
    return newGroup === null ? stays(account, []) : changes(account, { newGroup }, []);
  }),
};

export const accountAnswers: SignInAnswers<
  "buy" | "refund" | "delete_account" | "remove_member" | "say_whose_voice" | "delete_voice" | "make_group"
> = {
  buy: signedIn((account, answer) => {
    const buying = standing(account.buying, "asking");
    const now = answer === null ? buyingFailed(buying) : buyingOffered(buying, answer.address);
    return changes(account, { buying: now }, []);
  }),
  refund: signedIn((account, answer) => {
    const { refund } = account;
    switch (answer?.kind) {
      case undefined:
        return changes(account, { refund: rowUnreached(refund) }, [askingAccount(account.sign_in)]);
      case "end_session_first":
        return changes(account, { refund: rowHosting(standing(refund, "asking")) }, []);
      case "account_shown":
        return accountTold(account, answer, { refund: rowSettled(refund) });
    }
  }),
  delete_account: signedIn((account, answer) => {
    const { deletion } = account;
    return answer === null
      ? changes(account, { deletion: rowUnreached(deletion) }, [askingAccount(account.sign_in)])
      : changes(account, { deletion: rowHosting(standing(deletion, "asking")) }, []);
  }),
  say_whose_voice: voiceAnswered(),
  delete_voice: voiceAnswered(),
  remove_member: signedIn((account, answer) =>
    answer === null ? stays(account, [askingAccount(account.sign_in)]) : accountTold(account, answer, {}),
  ),
  make_group: signedIn((account, answer) =>
    answer === null
      ? changes(account, { newGroup: rowUnreached(account.newGroup) }, [])
      : changes(account, { group: answer.group, newGroup: rowSettled(account.newGroup) }, [
          askingAccount(account.sign_in),
        ]),
  ),
};

function signedIn<Told extends readonly unknown[]>(
  then: (account: SignInAt<"signed_in">, ...told: Told) => StepTo<SignInAt<"signed_in">>,
): SignInTapped<Told> {
  return onlyHappensWhile({ signed_in: then });
}

function askingOfVoice(
  asks: (voice: VoiceInGroup, account: SignInAt<"signed_in">) => Asked<"say_whose_voice" | "delete_voice">,
) {
  return signedIn((account) => {
    if (account.chosenVoice === null) {
      throw new Error("The person asked something of a voice with none chosen");
    }
    const chosenVoice = rowAsked(account.chosenVoice, asking(asks(account.chosenVoice.row.of, account)));
    return chosenVoice === null ? stays(account, []) : changes(account, { chosenVoice }, []);
  });
}

function voiceAnswered() {
  return signedIn((account, answer: AccountShown | null) => {
    const { chosenVoice } = account;
    if (answer !== null) {
      const voice = chosenVoice === null ? undefined : voiceNow(chosenVoice, answer.voices);
      const chosen = chosenVoice === null || voice === undefined ? null : rowTurnedTo(chosenVoice, voice);
      return accountTold(account, answer, { chosenVoice: chosen });
    }
    return changes(account, { chosenVoice: chosenVoice && rowUnreached(chosenVoice) }, [
      askingAccount(account.sign_in),
    ]);
  });
}

function isYours(whose: Whose): boolean {
  switch (whose) {
    case "yours":
      return true;
    case "nobodys":
    case "someones":
      return false;
  }
}

function isSameVoice(one: VoiceInGroup, other: VoiceInGroup): boolean {
  return one.group === other.group && one.id === other.id;
}

const voiceNow = (was: RowAsk<VoiceInGroup>, voices: readonly VoiceInGroup[]) =>
  voices.find((one) => isSameVoice(one, was.row.of));

function stillChosen(was: Account["chosenVoice"], voices: readonly VoiceInGroup[]) {
  const voice = was === null ? undefined : voiceNow(was, voices);
  if (was === null || voice === undefined) {
    return null;
  }
  return voice.whose === was.row.of.whose ? rowStill(was, voice) : rowTurnedTo(was, voice);
}

const groupIn = ({ groups }: AccountShown, was: Group | null) =>
  groups.find(({ id }) => id === was?.id) ?? groups[0] ?? null;

export function accountFirstTold(
  signIn: SignInAt<"checking" | "signing_in">,
  answer: AccountShown,
): StepTo<SignInAt<"signed_in">> {
  const { kind, ...told } = answer;
  return signedInTo(signIn, { ...told, group: groupIn(answer, signIn.group) }, [keeping({ signIn: told.sign_in })]);
}

type Moves = Pick<Parameters<typeof changes<SignInAt<"signed_in">>>[1], "refund" | "chosenVoice">;

export function accountTold(
  account: SignInAt<"signed_in">,
  answer: AccountShown,
  moves: Moves,
): StepTo<SignInAt<"signed_in">> {
  const { kind, ...told } = answer;
  const { buying, newGroup, chosenVoice } = account;
  return changes(
    account,
    {
      ...told,
      group: groupIn(answer, account.group),
      chosenVoice: stillChosen(chosenVoice, told.voices),
      buying: buyingRead(buying),
      newGroup: rowRead(newGroup),
      ...moves,
    },
    [keeping({ signIn: told.sign_in })],
  );
}

export const askedAgain: SignInHandler<readonly []> = mayComeLateWhile({
  signed_in: (account) => {
    const { refund, deletion, chosenVoice, newGroup } = account;
    const read = {
      refund: rowRead(refund),
      deletion: rowRead(deletion),
      chosenVoice: chosenVoice === null ? null : rowRead(chosenVoice),
      newGroup: rowRead(newGroup),
    };
    return changes(account, read, [askingAccount(account.sign_in)]);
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

function chosenShown(ask: RowAsk<VoiceInGroup>): ChosenVoiceShown {
  return { ...CLAIMING[ask.row.of.whose], ask: askShown(ask, "One moment.") };
}

function voicesShown({ groups, voices, chosenVoice }: Account): readonly GroupsVoicesShown[] {
  return groups
    .map((group) => ({
      group,
      voices: voices
        .filter((voice) => voice.group === group.id)
        .map((voice) => ({
          voice,
          chosen: chosenVoice !== null && isSameVoice(chosenVoice.row.of, voice) ? chosenShown(chosenVoice) : null,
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

export const deletionOpenShown = (page: PageHeld): boolean => isDeleting(rowOpen(pageIn(page).place));

function isDeleting(row: AccountRow | null): boolean {
  switch (row) {
    case "delete_account":
      return true;
    case "credits":
    case "receipt":
    case "refund":
    case "voices":
    case null:
      return false;
  }
}

export function accountShown(page: PageHeld): AccountPanelShown | null {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return null;
  }
  const { credits, buy_offers: buys, buying, buy_terms, refundable, deletion } = account;
  return {
    credits,
    buys,
    buyLine: buys.length === 0 ? "Buying Credits isn't open to your Account yet." : `Buy Credits. ${buy_terms}`,
    buyNote: buyingSays(buying),
    refund: {
      line:
        refundable === null
          ? `You have no unused bought Credits to refund. ${GIFTS_STAY}`
          : `${refundable} goes back to your card. ${GIFTS_STAY} ${CANT_BE_UNDONE}`,
      button: refundable === null ? null : `Refund ${refundable}`,
      ask: refundAskShown(account),
    },
    voices: voicesShown(account),
    deletion: {
      line: DELETING_DOES,

      ask: askShown(deletion, "Deleting your Account."),
    },
  };
}
