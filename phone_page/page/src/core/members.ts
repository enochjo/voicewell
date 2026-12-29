import type { AccountId, AccountShown, GroupId, Member } from "../wire/front_desk_asks";
import { asking } from "./front_desk";
import type { MembersHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { changes, standing, stays } from "./machine";
import { memberOpened, opensMembers } from "./place";
import { isAsking, type RowAsk, rowAsked, rowSays, rowSettled, rowUnreached } from "./row_ask";
import { accountIn } from "./sign_in";
import { type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

export const membersHandlers: Handlers<MembersHappening> = {
  member_tapped: onlyHappensAt({
    start: (place, { account }) =>
      place.member?.row.of === account ? changes(place, { member: null }, []) : memberOpened(place, account),
  }),
  remove_member_tapped: onlyHappensAt({
    start: (place, { member: { group, account } }, signIn) => {
      const signedIn = standing(signIn, "signed_in");
      const { sign_in } = signedIn;
      const group_may_go = membersOf(signedIn, group).length === 1;
      const ask = asking({ kind: "remove_member", sign_in, group, account, group_may_go });
      const member = rowAsked(rowOf(place.member, account), ask);
      return member === null ? stays(place, []) : changes(place, { member }, []);
    },
  }),
};

export const membersAnswers: PlaceAnswers<"remove_member"> = {
  remove_member: mayComeLate({
    start: (place, answer, { asked: { group, account } }) => {
      const { member } = place;
      if (member?.row.of !== account) {
        return stays(place, []);
      }
      switch (answer?.kind) {
        case undefined:
          return changes(place, { member: rowUnreached(member) }, []);
        case "account_shown": {
          const isStill = membersOf(answer, group).some((each) => each.account === account);
          return changes(place, { member: isStill ? rowSettled(member) : null }, []);
        }
        case "signed_out":
          return changes(place, { member: null }, []);
      }
    },
  }),
};

function rowOf(member: RowAsk<AccountId> | null, account: AccountId): RowAsk<AccountId> {
  if (member?.row.of !== account) {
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

export interface MembersShown {
  readonly others: readonly MemberShown[];
  readonly you: readonly MemberShown[];
}

export function membersShown(page: PageHeld): MembersShown | null {
  const place = placeIn(page, "start");
  const account = accountIn(pageIn(page).signIn);
  if (!opensMembers(place.open) || account === null || account.group === null) {
    return null;
  }
  const { id, name } = account.group;
  const members = membersOf(account, id);
  const shown = members.map((member) => {
    const ask = place.member?.row.of === member.account ? place.member : null;
    const whileAsking = member.you ? "Leaving the Group." : "Removing them.";
    return {
      ...member,
      line: member.you ? leavingDoes(name, members.length === 1) : removingDoes({ member: member.name, group: name }),
      note: ask === null ? null : rowSays(ask, whileAsking),
      ready: ask === null || !isAsking(ask),
    };
  });
  return { others: shown.filter(({ you }) => !you), you: shown.filter(({ you }) => you) };
}

function leavingDoes(group: string, last: boolean): string {
  return last
    ? `You're its last Member, so ${group} goes too, with its voices. This can't be undone.`
    : `You won't see ${group} or host its sessions any more. It keeps its voices, so delete yours first.`;
}

function removingDoes({ member, group }: { readonly member: string; readonly group: string }): string {
  return `${member} won't see ${group} or host its sessions any more. An Invite link lets them join again while a session is live.`;
}
