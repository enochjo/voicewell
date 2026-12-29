import type { AccountId, AccountShown, GroupId, MadeName, Member } from "../wire/front_desk_asks";
import { groupIn } from "./group_picked";
import type { MembersHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { changes, standing } from "./machine";
import { opensMembers, type Place } from "./place";
import { type AskShown, askShown, CANT_BE_UNDONE, rowAsked, rowSettled, rowUnreached } from "./row_ask";
import { openIn, rowAsks, rowIn, rowShut, rowTapped } from "./row_open";
import { accountIn } from "./sign_in";
import { type Handlers, mayComeLateFor, onlyHappensAt, type PlaceAnswers } from "./step";

export const membersHandlers: Handlers<MembersHappening> = {
  member_tapped: onlyHappensAt({
    start: (place, { account }) => changes(place, { member: rowTapped(place.member, account) }, []),
  }),
  remove_member_tapped: onlyHappensAt({
    start: (place, { member: { group, account } }, signIn) => {
      const { told } = standing(signIn, "signed_in");
      if (openIn(place.member) !== account) {
        throw new Error("The person removed a Member whose row isn't open");
      }
      const group_may_go = membersOf(told, group).length === 1;
      const removal = { kind: "remove_member", sign_in: told.sign_in, group, account, group_may_go } as const;
      return changes(place, { member: rowAsks(place.member, (row) => rowAsked(row, removal)) }, []);
    },
  }),
};

export const membersAnswers: PlaceAnswers<"remove_member"> = {
  remove_member: mayComeLateFor((place, _, { asked }) => memberOpenAt(place) === asked.account, {
    start: (place, answer, { asked: { group, account } }) => {
      const { member } = place;
      switch (answer?.kind) {
        case undefined:
          return changes(place, { member: rowAsks(member, rowUnreached) }, []);
        case "account_shown": {
          const isStill = membersOf(answer, group).some((each) => each.account === account);
          return changes(place, { member: isStill ? rowAsks(member, rowSettled) : rowShut(member) }, []);
        }
        case "signed_out":
          return changes(place, { member: rowShut(member) }, []);
      }
    },
  }),
};

function memberOpenAt(place: Place): AccountId | null {
  switch (place.kind) {
    case "start":
      return openIn(place.member);
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return null;
  }
}

function membersOf({ members }: Pick<AccountShown, "members">, of: GroupId): readonly Member[] {
  return members.filter(({ group }) => group === of);
}

export interface MemberShown extends Member {
  readonly line: string;
  readonly ask: AskShown;
}

export interface MembersShown {
  readonly others: readonly MemberShown[];
  readonly you: readonly MemberShown[];
}

export function membersShown(page: PageHeld): MembersShown | null {
  const place = placeIn(page, "start");
  const account = accountIn(pageIn(page).signIn);
  const group = account === null ? null : groupIn(account.group);
  if (!opensMembers(openIn(place.open)) || account === null || group === null) {
    return null;
  }
  const { id, name } = group;
  const members = membersOf(account.told, id);
  const open = rowIn(place.member);
  const shown = members.map((member) => {
    const ask = open?.row.of === member.account ? open.ask : null;
    const whileAsking = member.you ? "Leaving the Group." : "Removing them.";
    return {
      ...member,
      line: member.you ? leavingDoes(name, members.length === 1) : removingDoes({ member: member.name, group: name }),
      ask: askShown(ask ?? { kind: "idle" }, whileAsking),
    };
  });
  return { others: shown.filter(({ you }) => !you), you: shown.filter(({ you }) => you) };
}

function leavingDoes(group: MadeName, last: boolean): string {
  return last
    ? `You're its last Member, so ${group} goes too, with its voices. ${CANT_BE_UNDONE}`
    : `You won't see ${group} or host its sessions any more. It keeps its voices, so delete yours first.`;
}

function removingDoes({ member, group }: { readonly member: MadeName; readonly group: MadeName }): string {
  return `${member} won't see ${group} or host its sessions any more. An Invite link lets them join again while a session is live.`;
}
