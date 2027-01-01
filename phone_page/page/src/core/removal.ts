import { type Asked, asking, UNREACHED } from "./front_desk";
import type { RemovalHappening } from "./happening";
import { idOf } from "./own_voices";
import type { Account, Removable, Removal, SignedIn } from "./sign_in";
import type { SignInHandlers } from "./step";

export const removalHandlers: SignInHandlers<RemovalHappening> = {
  removal_tapped: (signIn, { of }) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person removed something while ${signIn.kind}`);
    }
    const stage = tappedBefore(signIn, of)?.stage;
    if (stage === "asking") {
      return { signIn, effects: [] };
    }
    const others = putBack(signIn);
    if (stage === undefined) {
      return { signIn: { ...signIn, removals: [...others, { of, stage: "waiting" }] }, effects: [] };
    }
    return {
      signIn: {
        ...signIn,
        removals: [...others, { of, stage: "asking" }],
        refund: of.kind === "refund" ? null : signIn.refund,
      },
      effects: [asking(askedFor(of, signIn))],
    };
  },
  elsewhere_tapped: (signIn) => ({
    signIn: signIn.kind === "signed_in" ? { ...signIn, removals: putBack(signIn) } : signIn,
    effects: [],
  }),
};

export function putBack({ removals }: Account): Account["removals"] {
  return removals.filter(({ stage }) => stage === "asking");
}

export function removalsStillMeant(before: Account | null, { money }: Pick<Account, "money">): Account["removals"] {
  const isMeant = ({ of, stage }: Removal) =>
    of.kind !== "refund" || stage === "asking" || of.amount === money?.refundable;
  return (before?.removals ?? []).filter(isMeant);
}

export function removalAnswered(account: SignedIn, asked: RemovalAsk, stage: "unreached" | null): SignedIn {
  const after = (removal: Removal): readonly Removal[] => {
    if (removal.stage !== "asking" || whatGoes(askedFor(removal.of, account)) !== whatGoes(asked)) {
      return [removal];
    }
    return stage === null ? [] : [{ ...removal, stage }];
  };
  return { ...account, removals: account.removals.flatMap(after) };
}

type RemovalAsk = Asked<"remove_member" | "delete_voice" | "refund">;

function askedFor(of: Removable, { sign_in }: Pick<Account, "sign_in">): RemovalAsk {
  switch (of.kind) {
    case "refund":
      return { kind: "refund", sign_in, amount: of.amount };
    case "delete_voice":
      return { kind: "delete_voice", sign_in, ...idOf(of.voice) };
    case "remove_member":
    case "leave_group":
    case "delete_group": {
      const { group, account } = of.member;
      return { kind: "remove_member", sign_in, group, account, group_may_go: of.kind === "delete_group" };
    }
  }
}

function whatGoes(asked: RemovalAsk): string {
  switch (asked.kind) {
    case "refund":
      return "the Credits";
    case "delete_voice":
      return `voice ${asked.voice} of Group ${asked.group}`;
    case "remove_member":
      return `Member ${asked.account} of Group ${asked.group}`;
  }
}

function tappedBefore(account: Account, of: Removable): Removal | undefined {
  const goes = (each: Removable) => whatGoes(askedFor(each, account));
  return account.removals.find(
    (removal) => goes(removal.of) === goes(of) && (removal.stage === "asking" || saysTheSame(removal.of, of)),
  );
}

function saysTheSame(one: Removable, other: Removable): boolean {
  return one.kind === other.kind && (one.kind !== "refund" || other.kind !== "refund" || one.amount === other.amount);
}

export interface RemovalShown {
  readonly of: Removable;
  readonly says: string;
  readonly stage: "offered" | "waiting" | "asking";
  readonly note: string | null;
}

export interface NameShown {
  readonly id: string | number;
  readonly name: string;
  readonly removal: RemovalShown;
}

export function removalShown(account: Account, of: Removable): RemovalShown {
  const tapped = tappedBefore(account, of);
  const isUnreached = tapped?.stage === "unreached";
  return {
    of,
    says: removes(of, tapped !== undefined && saysTheSame(tapped.of, of)),
    stage: isUnreached ? "waiting" : (tapped?.stage ?? "offered"),
    note: isUnreached ? UNREACHED : null,
  };
}

function removes(of: Removable, tapped: boolean): string {
  switch (of.kind) {
    case "refund":
      return tapped ? `Confirm refund of ${of.amount}` : `Refund ${of.amount}`;
    case "delete_voice":
      return `Delete ${of.voice.name}`;
    case "remove_member":
      return `Remove ${of.member.name}`;
    case "leave_group":
      return "Leave Group";
    case "delete_group":
      return "Delete Group";
  }
}
