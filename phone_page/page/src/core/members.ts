import type { AccountShown, GroupId, Member } from "../wire/front_desk_asks";
import { rowSays } from "./account";
import { asking } from "./front_desk";
import type { MembersHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { standing } from "./machine";
import { type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

export const membersHandlers: Handlers<MembersHappening> = {
  member_tapped: onlyHappensAt({
    start: (place, { account }) => {
      const member = place.member?.account === account ? null : { account, ask: null };
      return { to: { ...place, member }, effects: [] };
    },
  }),
  remove_member_tapped: onlyHappensAt({
    start: (place, { member: { group, account } }, signIn) => {
      const signedIn = standing(signIn, "signed_in");
      return {
        to: { ...place, member: { account, ask: "asking" } },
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
      if (place.member?.account !== account) {
        return { to: place, effects: [] };
      }
      const stays =
        answer?.kind === "account_shown" && membersOf(answer, group).some((each) => each.account === account);
      const open = { account, ask: answer === null ? "unreached" : null } as const;
      return { to: { ...place, member: answer === null || stays ? open : null }, effects: [] };
    },
  }),
};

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
  const { signIn } = pageIn(page);
  if (place.open !== "members" || signIn.kind !== "signed_in" || signIn.group === null) {
    return null;
  }
  const { id, name } = signIn.group;
  const members = membersOf(signIn, id);
  return members.map((member) => {
    const ask = place.member?.account === member.account ? place.member.ask : null;
    return {
      ...member,
      line: member.you ? leavingDoes(name, members.length === 1) : removingDoes({ member: member.name, group: name }),
      note: rowSays(ask, member.you ? "Leaving the Group." : "Removing them."),
      ready: ask !== "asking",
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
