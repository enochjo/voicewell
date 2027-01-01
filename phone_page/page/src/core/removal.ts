import type { Money } from "../wire/front_desk_asks";
import { type Asked, asking, UNREACHED } from "./front_desk";
import { idOf } from "./own_voices";
import {
  type Account,
  type AccountAsks,
  type AskFailed,
  asksChanged,
  type Removable,
  type Removal,
  type SignedIn,
} from "./sign_in";
import type { SignInStep } from "./step";

export function removalTapped(account: SignedIn, of: Removable): SignInStep {
  const stage = tappedBefore(account, of)?.stage;
  if (stage === "asking") {
    return { signIn: account, effects: [] };
  }
  const standing = allPutBack(account.asks);
  const failed = failedRefundIn(standing);
  const others = standing.filter((removal) => !goesWith(account, removal.of, of));
  const tapped: Removal =
    stage === "waiting"
      ? { of, stage: "asking" }
      : { of, stage: "waiting", failed: of.kind === "refund" ? failed : null };
  return {
    signIn: asksChanged(account, { removals: [...others, tapped] }),
    effects: stage === "waiting" ? [asking(askedFor(of, account))] : [],
  };
}

export function allPutBack({ removals }: AccountAsks): readonly Removal[] {
  return removals.flatMap(putBack);
}

function putBack(removal: Removal): readonly Removal[] {
  if (removal.stage !== "waiting") {
    return [removal];
  }
  const { of, failed } = removal;
  return of.kind === "refund" && failed !== null ? [{ of, stage: "offered", failed }] : [];
}

export function removalsStillMeant({ removals }: AccountAsks, money: Money | null): readonly Removal[] {
  return removals.flatMap((removal) =>
    removal.of.kind === "refund" && removal.of.amount !== money?.refundable ? putBack(removal) : [removal],
  );
}

export function removalAnswered(account: SignedIn, asked: RemovalAsk, failed: AskFailed | null): SignedIn {
  const after = (removal: Removal): readonly Removal[] => {
    const { of, stage } = removal;
    if (stage !== "asking" || whatGoes(askedFor(of, account)) !== whatGoes(asked)) {
      return [removal];
    }
    return failed === null ? [] : [{ of, stage: of.kind === "refund" ? "offered" : "waiting", failed }];
  };
  return asksChanged(account, { removals: account.asks.removals.flatMap(after) });
}

export function failedRefundIn(removals: readonly Removal[]): AskFailed | null {
  const refund = removals.find(({ of }) => of.kind === "refund");
  return refund === undefined || refund.stage === "asking" ? null : refund.failed;
}

type RemovalAsk = Asked<"remove_member" | "delete_voice" | "refund">;

function askedFor(of: Removable, { sign_in }: Pick<Account, "sign_in">): RemovalAsk {
  switch (of.kind) {
    case "refund":
      return { kind: "refund", sign_in };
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

function tappedBefore(account: Account, of: Removable): Exclude<Removal, { readonly stage: "offered" }> | undefined {
  return account.asks.removals
    .filter((removal) => removal.stage !== "offered")
    .find(
      (removal) => goesWith(account, removal.of, of) && (removal.stage === "asking" || saysTheSame(removal.of, of)),
    );
}

const goesWith = (account: Account, one: Removable, other: Removable): boolean =>
  whatGoes(askedFor(one, account)) === whatGoes(askedFor(other, account));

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
  return {
    of,
    says: removes(of, tapped !== undefined && saysTheSame(tapped.of, of)),
    stage: tapped?.stage ?? "offered",
    note: of.kind !== "refund" && tapped?.stage === "waiting" ? whyFailed(tapped.failed) : null,
  };
}

export function whyFailed(failed: AskFailed | null): string | null {
  switch (failed) {
    case null:
      return null;
    case "hosting":
      return "End your session first. If it has just ended, try again in a minute.";
    case "unreached":
      return UNREACHED;
  }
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
