import { type MemberShown, membersShown } from "../core/members";
import { openShown } from "../core/start";
import { useLastShown } from "../look/hooks/kept";
import { FOLDS } from "../look/motion";
import { PersonIcon, SignOutIcon } from "../parts/icons";
import { DangerButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";

const LEAVE_GROUP = "Leave Group";

export function Members() {
  const { happened, page } = usePage();
  const shown = useLastShown(membersShown(page));
  if (shown === null) {
    return null;
  }
  const row = (member: MemberShown): RowShown<MemberShown["account"]> => ({
    name: member.account,
    icon: member.you ? <SignOutIcon /> : <PersonIcon />,
    label: member.you ? LEAVE_GROUP : member.name,
    danger: member.you,
    end: null,
    opens: (
      <RowSays line={member.line} note={member.ask.note}>
        <DangerButton
          onClick={member.ask.kind === "ready" ? () => happened({ kind: "remove_member_tapped", member }) : null}
        >
          {member.you ? LEAVE_GROUP : "Remove from Group"}
        </DangerButton>
      </RowSays>
    ),
    tapped: { kind: "member_tapped", account: member.account },
  });
  const { others, you } = shown;
  return (
    <Rows
      open={openShown(page).member}
      folds={FOLDS}
      cards={[...(others.length === 0 ? [] : [others.map(row)]), ...(you.length === 0 ? [] : [you.map(row)])]}
    />
  );
}
