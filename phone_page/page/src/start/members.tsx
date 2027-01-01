import { membersShown } from "../core/members";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import { SignOutIcon, TrashIcon } from "../parts/icons";
import { NamesWithX, RemovalNote, RemoveButton } from "../parts/removal";
import { Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import "./members.css";

export function Members() {
  const { page } = usePage();
  const [shown] = useKeptUntilGone(membersShown(page));
  if (shown === null) {
    return null;
  }
  const { others, own } = shown;
  return (
    <>
      {others.length === 0 ? null : (
        <>
          <p className="quiet-line members-title">Members</p>
          <NamesWithX names={others} />
          <hr className="hairline" />
        </>
      )}
      <RemovalNote note={own.note} />
      {own.stage === "offered" ? (
        <Rows
          open={null}
          folds={FOLDS}
          cards={[
            [
              {
                name: own.of.kind,
                icon: own.of.kind === "delete_group" ? <TrashIcon /> : <SignOutIcon />,
                label: own.says,
                danger: true,
                end: null,
                opens: null,
                tapped: { kind: "removal_tapped", of: own.of },
              },
            ],
          ]}
        />
      ) : (
        <RemoveButton removal={own} />
      )}
    </>
  );
}
