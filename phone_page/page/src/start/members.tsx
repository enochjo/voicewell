import { type MemberShown, membersShown } from "../core/members";
import type { PlaceOf } from "../core/place";
import { FOLDS, useKeptUntilGone } from "../look/motion";
import { PersonIcon, SignOutIcon } from "../parts/icons";
import { DangerButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";

export function Members({ place }: { readonly place: PlaceOf<"start"> }) {
  const { happened, signIn } = usePage();
  const [shown] = useKeptUntilGone(place.open === "members" ? membersShown(place, signIn) : null);
  if (shown === null) {
    return null;
  }
  const row = (member: MemberShown): RowShown<number> => ({
    name: member.account,
    icon: member.you ? <SignOutIcon /> : <PersonIcon />,
    label: member.you ? "Leave Group" : member.name,
    danger: member.you,
    end: null,
    opens: (
      <RowSays line={member.line} note={member.note}>
        <DangerButton onClick={member.ready ? () => happened({ kind: "remove_member_tapped", member }) : null}>
          {member.you ? "Leave Group" : "Remove from Group"}
        </DangerButton>
      </RowSays>
    ),
  });
  const cards = [shown.filter(({ you }) => !you), shown.filter(({ you }) => you)];
  return (
    <Rows
      open={place.member?.account ?? null}
      folds={FOLDS}
      tapped={(account) => happened({ kind: "member_tapped", account })}
      cards={cards.filter(({ length }) => length > 0).map((card) => card.map(row))}
    />
  );
}
