import type { AccountId, AccountShown, GroupId, Member } from "../wire/front_desk_asks";
import { asking } from "./front_desk";
import type { MembersHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { standing } from "./machine";
import { isOnMembers, type MemberOpen, memberOpened } from "./place";
import { isAsking, rowAsked, rowSays, rowSettled, rowUnreached } from "./row_ask";
import { accountIn } from "./sign_in";
import { type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

export const membersHandlers: Handlers<MembersHappening> = {
  member_tapped: onlyHappensAt({
    start: (place, { account }) => ({
      to: place.member?.account === account ? { ...place, member: null } : memberOpened(place, account),
      effects: [],
    }),
  }),
  remove_member_tapped: onlyHappensAt({
    start: (place, { member: { group, account } }, signIn) => {
      const signedIn = standing(signIn, "signed_in");
      const ask = rowAsked(rowOf(place.member, account).ask);
      if (ask === null) {
        return { to: place, effects: [] };
      }
      return {
        to: { ...place, member: { account, ask } },
        effects: [
          asking({
            kind: "remove_member",
            sign_in: signedIn.sign_in,
            group,
            account,
            group_may_go: membersOf(signedIn, group).length === 1,
          }),
        ],
      };
    },
  }),
};

export const membersAnswers: PlaceAnswers<"remove_member"> = {
  remove_member: mayComeLate({
    start: (place, answer, { asked: { group, account } }) => {
      const { member } = place;
      if (member?.account !== account) {
        return { to: place, effects: [] };
      }
      switch (answer?.kind) {
        case undefined:
          return { to: { ...place, member: { account, ask: rowUnreached(member.ask) } }, effects: [] };
        case "account_shown": {
          const isStill = membersOf(answer, group).some((each) => each.account === account);
          const still = isStill ? { account, ask: rowSettled(member.ask) } : null;
          return { to: { ...place, member: still }, effects: [] };
        }
        case "signed_out":
          return { to: { ...place, member: null }, effects: [] };
      }
    },
  }),
};

function rowOf(member: MemberOpen | null, account: AccountId): MemberOpen {
  if (member?.account !== account) {
    throw new Error("The person removed a Member whose row isn't open");
  }
  return member;
}

function membersOf({ members }: Pick<AccountShown, "members">, of: GroupId): readonly Member[] {
  return members.filter(({ group }) => group === of);
}

export interface MemberShown extends Member {
  readonly line: string;
  readonly note: string | null;
  readonly ready: boolean;
}

export function membersShown(page: PageHeld): readonly MemberShown[] | null {
  const place = placeIn(page, "start");
  const account = accountIn(pageIn(page).signIn);
  if (!isOnMembers(place) || account === null || account.group === null) {
    return null;
  }
  const { id, name } = account.group;
  const members = membersOf(account, id);
  return members.map((member) => {
    const ask = place.member?.account === member.account ? place.member.ask : null;
    const whileAsking = member.you ? "Leaving the Group." : "Removing them.";
    return {
      ...member,
      line: member.you ? leavingDoes(name, members.length === 1) : removingDoes({ member: member.name, group: name }),
      note: ask === null ? null : rowSays(ask, whileAsking),
      ready: ask === null || !isAsking(ask),
    };
  });
}

function leavingDoes(group: string, last: boolean): string {
  return last
    ? `You're its last Member, so ${group} goes too, with its voices. This can't be undone.`
    : `You won't see ${group} or host its sessions any more. It keeps its voices, so delete yours first.`;
}

function removingDoes({ member, group }: { readonly member: string; readonly group: string }): string {
  return `${member} won't see ${group} or host its sessions any more. An Invite link lets them join again while a session is live.`;
}
