import { type Asked, asking, UNREACHED } from "./front_desk";
import type { RemovalHappening } from "./happening";
import { idOf, isVoice } from "./own_voices";
import type { Account, Removable, Removal, SignedIn } from "./sign_in";
import type { SignInHandlers } from "./step";

export const removalHandlers: SignInHandlers<RemovalHappening> = {
  removal_tapped: (signIn, { of }) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person removed something while ${signIn.kind}`);
    }
    const { removal } = signIn;
    if (removal?.stage === "asking") {
      return { signIn, effects: [] };
    }
    if (removal === null || !isSame(removal.of, of)) {
      return { signIn: { ...signIn, removal: { of, stage: "waiting" } }, effects: [] };
    }
    return {
      signIn: {
        ...signIn,
        removal: { of, stage: "asking" },
        refund: of.kind === "refund" ? null : signIn.refund,
      },
      effects: [asking(askedFor(of, signIn))],
    };
  },
  elsewhere_tapped: (signIn) => ({
    signIn: signIn.kind === "signed_in" ? { ...signIn, removal: putBack(signIn) } : signIn,
    effects: [],
  }),
};

export function putBack({ removal }: Account): Removal | null {
  return removal?.stage === "asking" ? removal : null;
}

export function removalStillMeant(before: Account | null, { money }: Pick<Account, "money">): Removal | null {
  const removal = before?.removal ?? null;
  const isOfAnotherAmount = removal?.of.kind === "refund" && removal.of.amount !== money?.refundable;
  return isOfAnotherAmount && removal.stage === "waiting" ? null : removal;
}

function askedFor(of: Removable, { sign_in }: SignedIn): Asked<"remove_member" | "delete_voice" | "refund"> {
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

function isSame(one: Removable, other: Removable): boolean {
  switch (one.kind) {
    case "refund":
      return other.kind === "refund" && one.amount === other.amount;
    case "delete_voice":
      return other.kind === "delete_voice" && isVoice(one.voice, idOf(other.voice));
    case "remove_member":
    case "leave_group":
    case "delete_group":
      return (
        one.kind === other.kind &&
        one.member.group === other.member.group &&
        one.member.account === other.member.account
      );
  }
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

export function removalShown({ removal }: Account, of: Removable): RemovalShown {
  const stage = removal !== null && isSame(removal.of, of) ? removal.stage : "offered";
  const unreached = stage === "unreached";
  return { of, says: removes(of, stage), stage: unreached ? "waiting" : stage, note: unreached ? UNREACHED : null };
}

function removes(of: Removable, stage: RemovalShown["stage"] | "unreached"): string {
  switch (of.kind) {
    case "refund":
      return stage === "offered" ? `Refund ${of.amount}` : `Confirm refund of ${of.amount}`;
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
