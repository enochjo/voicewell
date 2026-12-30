import type { AccountShown, Member } from "../wire/front_desk_asks";
import { rowSays } from "./account";
import { type AnswerHandlers, asking } from "./front_desk";
import type { MembersHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import type { Place } from "./place";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

export const membersHandlers: Handlers<MembersHappening> = {
  member_tapped: (place, { account }) => {
    assertShowing(place, "start");
    const member = place.member?.account === account ? null : { account, ask: null };
    return { place: { ...place, member }, effects: [] };
  },
  remove_member_tapped: (place, { member: { group, account } }, signIn) => {
    assertShowing(place, "start");
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person removed a Member while ${signIn.kind}`);
    }
    return {
      place: { ...place, member: { account, ask: "asking" } },
      effects: [
        asking({
          kind: "remove_member",
          sign_in: signIn.sign_in,
          group,
          account,
          group_may_go: membersOf(signIn, group).length === 1,
        }),
      ],
    };
  },
};

export const membersAnswers: AnswerHandlers<"remove_member", Place, Step> = {
  remove_member: (place, answer, { asked: { group, account } }) => {
    if (place.kind !== "start" || place.member?.account !== account) {
      return unchanged(place);
    }
    const stays = answer?.kind === "account_shown" && membersOf(answer, group).some((each) => each.account === account);
    const open = { account, ask: answer === null ? "unreached" : null } as const;
    return { place: { ...place, member: answer === null || stays ? open : null }, effects: [] };
  },
};

function membersOf({ members }: Pick<AccountShown, "members">, of: number): readonly Member[] {
  return (members ?? []).filter(({ group }) => group === of);
}

export interface MemberShown extends Member {
  readonly line: string;
  readonly note: string | null;
  readonly ready: boolean;
}

export function membersShown(page: PageHeld): readonly MemberShown[] | null {
  const place = placeIn(page, "start");
  const { signIn } = pageIn(page);
  if (place.open !== "members" || signIn.kind !== "signed_in" || signIn.group === null || signIn.members === null) {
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
