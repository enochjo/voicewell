import type { AccountShown, Group, Member } from "../wire/front_desk_asks";
import type { AnsweredTo, Asked } from "./front_desk";
import { isVoice } from "./own_voices";
import type { Account } from "./sign_in";

type Facts = Pick<Account, "groups" | "members" | "voices" | "money">;

type AccountAsk =
  | "see_account"
  | "sign_in"
  | "delete_account"
  | "refund"
  | "say_whose_voice"
  | "delete_voice"
  | "remove_member";

export type AccountAnswered = AnsweredTo<AccountAsk>;

interface News {
  readonly facts: Facts & Pick<Account, "toldAt">;
  readonly isOvertaken: boolean;
}

export function newsIn(before: Account | null, answer: AccountShown, { asked, askedAt, at }: AccountAnswered): News {
  if (before === null || askedAt >= before.toldAt) {
    return { facts: { ...factsIn(answer), toldAt: at }, isOvertaken: false };
  }
  const changed = changedBy(before, answer, asked);
  return {
    facts: changed === null ? { ...factsIn(before), toldAt: before.toldAt } : { ...changed, toldAt: at },
    isOvertaken: true,
  };
}

export function newsOfGroupMade({ groups }: Account, made: Group, at: number): Pick<Account, "groups" | "toldAt"> {
  return { groups: [...groups.filter(({ id }) => id !== made.id), made], toldAt: at };
}

const factsIn = ({ groups, members, voices, money }: Facts): Facts => ({ groups, members, voices, money });

function changedBy(before: Account, answer: AccountShown, asked: Asked<AccountAsk>): Facts | null {
  const held = factsIn(before);
  switch (asked.kind) {
    case "see_account":
    case "sign_in":
    case "delete_account":
      return null;
    case "refund":
      return { ...held, money: answer.money };
    case "say_whose_voice":
    case "delete_voice": {
      const now = answer.voices.filter((voice) => isVoice(voice, asked));
      return { ...held, voices: held.voices.flatMap((voice) => (isVoice(voice, asked) ? now : [voice])) };
    }
    case "remove_member":
      return answer.groups.some(({ id }) => id === asked.group)
        ? { ...held, members: withoutRemoved(held.members, answer, asked) }
        : withoutGroup(held, asked.group);
  }
}

function withoutRemoved(
  members: Facts["members"],
  answer: AccountShown,
  { group, account }: Asked<"remove_member">,
): Facts["members"] {
  const isAskedOf = (member: Member) => member.group === group && member.account === account;
  return answer.members?.some(isAskedOf) ? members : (members?.filter((member) => !isAskedOf(member)) ?? null);
}

function withoutGroup({ groups, members, voices, money }: Facts, gone: Group["id"]): Facts {
  return {
    groups: groups.filter(({ id }) => id !== gone),
    members: members?.filter(({ group }) => group !== gone) ?? null,
    voices: voices.filter(({ group }) => group !== gone),
    money,
  };
}
