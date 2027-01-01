import type { Money } from "../wire/front_desk_asks";
import { type Asked, asking, whyFailed } from "./front_desk";
import { idOf } from "./own_voices";
import {
  type Account,
  type AccountAsks,
  asksChanged,
  type NameRemovable,
  type RefundAsked,
  type Refundable,
  type Removable,
  type Removal,
  type SignedIn,
} from "./sign_in";
import type { SignInStep } from "./step";

export function removalTapped(account: SignedIn, of: Removable): SignInStep {
  return of.kind === "refund" ? refundTapped(account, of) : nameTapped(account, of);
}

function refundTapped(account: SignedIn, { amount }: Refundable): SignInStep {
  const { refund } = account.asks;
  if (refund?.stage === "asking") {
    return { signIn: account, effects: [] };
  }
  const { removals } = allPutBack(account.asks);
  return refund?.stage === "waiting" && refund.amount === amount
    ? {
        signIn: asksChanged(account, { refund: { stage: "asking", amount }, removals }),
        effects: [asking({ kind: "refund", sign_in: account.sign_in, amount })],
      }
    : {
        signIn: asksChanged(account, {
          refund: { stage: "waiting", amount, failed: refund?.failed ?? null },
          removals,
        }),
        effects: [],
      };
}

function nameTapped(account: SignedIn, of: NameRemovable): SignInStep {
  const stage = tappedBefore(account, of)?.stage;
  if (stage === "asking") {
    return { signIn: account, effects: [] };
  }
  const { refund, removals } = allPutBack(account.asks);
  const tapped: Removal = stage === "waiting" ? { of, stage: "asking" } : { of, stage: "waiting", failed: null };
  return {
    signIn: asksChanged(account, { refund, removals: [...removals, tapped] }),
    effects: stage === "waiting" ? [asking(askedFor(of, account))] : [],
  };
}

export function allPutBack({ refund, removals }: AccountAsks): Pick<AccountAsks, "refund" | "removals"> {
  return { refund: refundPutBack(refund), removals: stillAsked(removals) };
}

function refundPutBack(refund: RefundAsked | null): RefundAsked | null {
  if (refund?.stage !== "waiting") {
    return refund;
  }
  return refund.failed === null ? null : { stage: "offered", failed: refund.failed };
}

export const stillAsked = (removals: readonly Removal[]): readonly Removal[] =>
  removals.filter(({ stage }) => stage === "asking");

export function refundStillMeant({ refund }: AccountAsks, money: Money | null): RefundAsked | null {
  return refund?.stage === "waiting" && refund.amount !== money?.refundable ? refundPutBack(refund) : refund;
}

export function removalAnswered(account: SignedIn, asked: RemovalAsk, failed: "unreached" | null): SignedIn {
  const after = (removal: Removal): readonly Removal[] => {
    if (removal.stage !== "asking" || whatGoes(askedFor(removal.of, account)) !== whatGoes(asked)) {
      return [removal];
    }
    return failed === null ? [] : [{ of: removal.of, stage: "waiting", failed }];
  };
  return asksChanged(account, { removals: account.asks.removals.flatMap(after) });
}

type RemovalAsk = Asked<"remove_member" | "delete_voice">;

function askedFor(of: NameRemovable, { sign_in }: Pick<Account, "sign_in">): RemovalAsk {
  switch (of.kind) {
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
    case "delete_voice":
      return `voice ${asked.voice} of Group ${asked.group}`;
    case "remove_member":
      return `Member ${asked.account} of Group ${asked.group}`;
  }
}

function tappedBefore(account: Account, of: NameRemovable): Removal | undefined {
  const goes = (each: NameRemovable) => whatGoes(askedFor(each, account));
  return account.asks.removals.find(
    (removal) => goes(removal.of) === goes(of) && (removal.stage === "asking" || removal.of.kind === of.kind),
  );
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

export function refundShown({ asks: { refund } }: Account, amount: string): RemovalShown {
  const tapped = refund?.stage === "offered" ? null : refund;
  const isConfirming = tapped?.amount === amount;
  return {
    of: { kind: "refund", amount },
    says: isConfirming ? `Confirm refund of ${amount}` : `Refund ${amount}`,
    stage: tapped?.stage === "waiting" && !isConfirming ? "offered" : (tapped?.stage ?? "offered"),
    note: null,
  };
}

export function removalShown(account: Account, of: NameRemovable): RemovalShown {
  const tapped = tappedBefore(account, of);
  return {
    of,
    says: removes(of),
    stage: tapped?.stage ?? "offered",
    note: tapped?.stage === "waiting" ? whyFailed(tapped.failed) : null,
  };
}

function removes(of: NameRemovable): string {
  switch (of.kind) {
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
