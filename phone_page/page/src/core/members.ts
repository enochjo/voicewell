import { type PageHeld, pageIn, placeIn } from "./held";
import { type NameShown, type RemovalShown, removalShown } from "./removal";

export interface MembersShown {
  readonly others: readonly NameShown[];
  readonly own: RemovalShown;
}

export function membersShown(page: PageHeld): MembersShown | null {
  const place = placeIn(page, "start");
  const { signIn } = pageIn(page);
  if (place.open !== "groups" || signIn.kind !== "signed_in") {
    return null;
  }
  const members = (signIn.members ?? []).filter(({ group }) => group === signIn.group?.id);
  const you = members.find((member) => member.you);
  if (you === undefined) {
    return null;
  }
  const others = members.filter((member) => !member.you);
  return {
    others: others.map((member) => ({
      id: member.account,
      name: member.name,
      removal: removalShown(signIn, { kind: "remove_member", member }),
    })),
    own: removalShown(signIn, { kind: others.length === 0 ? "delete_group" : "leave_group", member: you }),
  };
}
