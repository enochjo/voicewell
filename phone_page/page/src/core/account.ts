import type { AccountShown, Group, Money, SignedOut, SignInMark, VoiceInGroup, Whose } from "../wire/front_desk_asks";
import { buyingAsked, buyingFailed, buyingOffered, buyingRead, buyingSays } from "./buying";
import { type AnswerTo, type AskEffect, type Asked, type AskName, asking } from "./front_desk";
import { groupAmong, groupTapped } from "./group_picked";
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
  rowAsked,
  rowHosting,
  rowRead,
  rowSettled,
  rowUnreached,
} from "./row_ask";
import { type RowAt, type RowOpen, rowAsks, rowIn, rowOpened, rowShut, rowStill } from "./row_open";
import { type Account, accountIn, type SignInAt, signedInTo } from "./sign_in";
import { mayComeLateWhile, onlyHappensWhile, type SignInHandler, type SignInHandlers, type SignInTapped } from "./step";

export type SignInAnswers<Name extends AskName> = {
  readonly [Each in Name]: SignInHandler<readonly [answer: Exclude<AnswerTo<Each>, SignedOut> | null]>;
};

export const accountHandlers: SignInHandlers<AccountHappening> = {
  buy_tapped: signedIn((account, { offer }) => {
    const ask = asking({ kind: "buy", sign_in: account.told.sign_in, offer });
    return changes(account, { buying: buyingAsked(account.buying, ask) }, []);
  }),
  refund_tapped: signedIn((account) => {
    const ask = asking({ kind: "refund", sign_in: account.told.sign_in });
    return changes(account, { refund: rowAsked(account.refund, ask) }, []);
  }),
  delete_account_tapped: signedIn((account) => {
    const ask = asking({ kind: "delete_account", sign_in: account.told.sign_in });
    return changes(account, { deletion: rowAsked(account.deletion, ask) }, []);
  }),
  voice_tapped: signedIn((account, { voice }) => changes(account, { chosenVoice: voiceTapped(account, voice) }, [])),
  whose_voice_tapped: askingOfVoice((voice, sign_in) => ({
    kind: "say_whose_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
    mine: !isYours(voice.whose),
  })),
  delete_voice_tapped: askingOfVoice((voice, sign_in) => ({
    kind: "delete_voice",
    sign_in,
    group: voice.group,
    voice: voice.id,
  })),
  group_chosen: signedIn((account, { group }) => changes(account, { group: groupTapped(account.group, group) }, [])),
  group_named: signedIn((account, { name }) => {
    const ask = asking({ kind: "make_group", sign_in: account.told.sign_in, name });
    return name.trim() === ""
      ? stays(account, [])
      : changes(account, { newGroup: rowAsked(account.newGroup, ask) }, []);
  }),
};

export const accountAnswers: SignInAnswers<
  "buy" | "refund" | "delete_account" | "remove_member" | "say_whose_voice" | "delete_voice" | "make_group"
> = {
  buy: signedIn((account, answer) => {
    const buying = standing(account.buying, "asking");
    return changes(
      account,
      { buying: answer === null ? buyingFailed(buying) : buyingOffered(buying, answer.address) },
      [],
    );
  }),
  refund: signedIn((account, answer) => {
    const { refund } = account;
    switch (answer?.kind) {
      case undefined:
        return changes(account, { refund: rowUnreached(refund) }, [askingAccount(account.told.sign_in)]);
      case "end_session_first":
        return changes(account, { refund: rowHosting(standing(refund, "asking")) }, []);
      case "account_shown":
        return changes(account, { ...read(account, answer, onceRead), refund: rowSettled(refund) }, markKept(answer));
    }
  }),
  delete_account: signedIn((account, answer) => {
    const { deletion } = account;
    return answer === null
      ? changes(account, { deletion: rowUnreached(deletion) }, [askingAccount(account.told.sign_in)])
      : changes(account, { deletion: rowHosting(standing(deletion, "asking")) }, []);
  }),
  say_whose_voice: voiceAnswered(),
  delete_voice: voiceAnswered(),
  remove_member: signedIn((account, answer) =>
    answer === null ? stays(account, [askingAccount(account.told.sign_in)]) : accountTold(account, answer),
  ),
  make_group: signedIn((account, answer) =>
    answer === null
      ? changes(account, { newGroup: rowUnreached(account.newGroup) }, [])
      : changes(account, { group: groupTapped(account.group, answer.group), newGroup: rowSettled(account.newGroup) }, [
          askingAccount(account.told.sign_in),
        ]),
  ),
};

function signedIn<Told extends readonly unknown[]>(
  then: (account: SignInAt<"signed_in">, ...told: Told) => StepTo<SignInAt<"signed_in">>,
): SignInTapped<Told> {
  return onlyHappensWhile({ signed_in: then });
}

function voiceTapped({ chosenVoice }: Account, voice: VoiceInGroup): StepTo<RowOpen<VoiceInGroup>> {
  const chosen = rowIn(chosenVoice);
  if (chosen !== null && isAsking(chosen.ask)) {
    return stays(chosenVoice, []);
  }
  return chosen !== null && isSameVoice(chosen.row.of, voice) ? rowShut(chosenVoice) : rowOpened(chosenVoice, voice);
}

function askingOfVoice(asks: (voice: VoiceInGroup, mark: SignInMark) => Asked<"say_whose_voice" | "delete_voice">) {
  return signedIn((account) => {
    const { row } = standing(account.chosenVoice, "open");
    const ask = asking(asks(row.of, account.told.sign_in));
    return changes(account, { chosenVoice: rowAsks(account.chosenVoice, (was) => rowAsked(was, ask)) }, []);
  });
}

function voiceAnswered() {
  return signedIn((account, answer: AccountShown | null) =>
    answer === null
      ? changes(account, { chosenVoice: rowAsks(account.chosenVoice, rowUnreached) }, [
          askingAccount(account.told.sign_in),
        ])
      : changes(account, read(account, answer, rowOpened), markKept(answer)),
  );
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

type StillThere = (was: RowOpen<VoiceInGroup>, voice: VoiceInGroup) => StepTo<RowOpen<VoiceInGroup>>;

function voiceNow(
  was: RowOpen<VoiceInGroup>,
  { voices }: AccountShown,
  still: StillThere,
): StepTo<RowOpen<VoiceInGroup>> {
  const chosen = rowIn(was);
  const voice = chosen === null ? undefined : voices.find((one) => isSameVoice(one, chosen.row.of));
  return voice === undefined ? rowShut(was) : still(was, voice);
}

function onceRead(was: RowOpen<VoiceInGroup>, voice: VoiceInGroup): StepTo<RowOpen<VoiceInGroup>> {
  const chosen = rowIn(was);
  return chosen?.row.of.whose === voice.whose ? rowStill(chosen, voice) : rowOpened(was, voice);
}

export function accountFirstTold(
  signIn: Parameters<typeof signedInTo>[0],
  answer: AccountShown,
): StepTo<SignInAt<"signed_in">> {
  return signedInTo(signIn, answer, markKept(answer));
}

const markKept = ({ sign_in }: AccountShown) => [keeping({ signIn: sign_in })];

const read = ({ group, chosenVoice, buying, newGroup }: Account, told: AccountShown, still: StillThere) => ({
  told,
  group: groupAmong(group, told),
  chosenVoice: voiceNow(chosenVoice, told, still),
  buying: buyingRead(buying),
  newGroup: rowRead(newGroup),
});

export const accountTold = (account: SignInAt<"signed_in">, answer: AccountShown): StepTo<SignInAt<"signed_in">> =>
  changes(account, read(account, answer, onceRead), markKept(answer));

export const askedAgain: SignInHandler<readonly []> = mayComeLateWhile({
  signed_in: (account) => {
    const { refund, deletion, chosenVoice, newGroup } = account;
    return changes(
      account,
      {
        refund: rowRead(refund),
        deletion: rowRead(deletion),
        chosenVoice: rowAsks(chosenVoice, rowRead),
        newGroup: rowRead(newGroup),
      },
      [askingAccount(account.told.sign_in)],
    );
  },
});

export function askingAccount(mark: SignInMark | null): AskEffect {
  return asking({ kind: "see_account", sign_in: mark });
}

function refundAskShown({ refund, told: { refunded } }: Account): AskShown {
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
  readonly credits: Money;
  readonly called: string;
  readonly buys: readonly (AccountShown["buy_offers"][number] & { readonly offer: number })[];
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

function chosenShown({ row, ask }: RowAt<"open", VoiceInGroup>): ChosenVoiceShown {
  return { ...CLAIMING[row.of.whose], ask: askShown(ask, "One moment.") };
}

function voicesShown({ told: { groups, voices }, chosenVoice }: Account): readonly GroupsVoicesShown[] {
  const chosen = rowIn(chosenVoice);
  return groups
    .map((group) => ({
      group,
      voices: voices
        .filter((voice) => voice.group === group.id)
        .map((voice) => ({
          voice,
          chosen: chosen !== null && isSameVoice(chosen.row.of, voice) ? chosenShown(chosen) : null,
        })),
    }))
    .filter((shown) => shown.voices.length > 0);
}

export function latestReceiptShown(page: PageHeld, time: TimeShown): ReceiptShown | null {
  const latest = accountIn(pageIn(page).signIn)?.told.receipts[0];
  return latest === undefined ? null : receiptShown(latest, time);
}

const GIFTS_STAY = "Gifts are never refunded.";

const DELETING_DOES = `Your bought Credits go back to your card. Voices you said are yours go too, and so do Groups with no other Member. Delete any other voice under Voices first. Records of payments and sessions stay, with the Group's name but not yours. ${CANT_BE_UNDONE}`;

export const deletionOpenShown = (page: PageHeld): boolean => isDeleting(rowOpen(pageIn(page).place));

function isDeleting(row: AccountRow | "shut"): boolean {
  switch (row) {
    case "delete_account":
      return true;
    case "credits":
    case "receipt":
    case "refund":
    case "voices":
    case "shut":
      return false;
  }
}

export function accountShown(page: PageHeld): AccountPanelShown | null {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return null;
  }
  const { told, buying, deletion } = account;
  const { credits, buy_offers: buys, buy_terms, refundable } = told;
  return {
    credits,
    called: `Account, ${credits}`,
    buys: buys.map((each, offer) => ({ ...each, offer })),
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
