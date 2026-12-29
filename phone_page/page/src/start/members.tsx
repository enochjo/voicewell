import { type MemberShown, membersShown } from "../core/members";
import { openShown } from "../core/start";
import { useLastShown } from "../look/hooks/kept";
import { FOLDS } from "../look/motion";
import { PersonIcon, SignOutIcon } from "../parts/icons";
import { DangerButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";

export function Members() {
  const { happened, page } = usePage();
  const shown = useLastShown(membersShown(page));
  if (shown === null) {
    return null;
  }
  const row = (member: MemberShown): RowShown<MemberShown["account"]> => ({
    name: member.account,
    icon: member.you ? <SignOutIcon /> : <PersonIcon />,
    label: member.you ? "Leave Group" : member.name,
    danger: member.you,
    end: null,
    opens: (
      <RowSays line={member.line} note={member.ask.note}>
        <DangerButton
          onClick={member.ask.kind === "ready" ? () => happened({ kind: "remove_member_tapped", member }) : null}
        >
          {member.you ? "Leave Group" : "Remove from Group"}
        </DangerButton>
      </RowSays>
    ),
    tapped: { kind: "member_tapped", account: member.account },
  });
  const cards = [shown.filter(({ you }) => !you), shown.filter(({ you }) => you)];
  return (
    <Rows
      open={openShown(page).member}
      folds={FOLDS}
      cards={cards.filter(({ length }) => length > 0).map((card) => card.map(row))}
    />
  );
}
