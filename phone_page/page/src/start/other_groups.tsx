import { type ReactNode, useRef } from "react";
import { type GroupsShown, groupsShown } from "../core/start";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { NewGroupIcon } from "../parts/icons";
import { Under } from "../parts/under";
import { usePage } from "../world/page_given";
import "./other_groups.css";

export function BelowOtherGroups({ folds, children }: { readonly folds: Timed; readonly children: ReactNode }) {
  const { page } = usePage();
  const below = useRef<HTMLDivElement>(null);
  useSent(() => [{ part: below.current, line: below.current?.offsetTop ?? 0, cuts: null }], folds, null);
  const { others: now } = groupsShown(page);
  const open = now !== null;
  const [others, foldedAway] = useKeptUntilGone(now);
  return (
    <div className="below-other-groups">
      {others === null ? null : (
        <div className="other-groups">
          <Under open={open} folds={folds} foldedAway={open ? null : foldedAway}>
            <OtherGroups others={others} />
          </Under>
        </div>
      )}
      <div ref={below}>{children}</div>
    </div>
  );
}

function OtherGroups({ others }: { readonly others: NonNullable<GroupsShown["others"]> }) {
  const { happened } = usePage();
  return (
    <>
      {others.length === 0 ? null : <p className="quiet-line switch-to">Switch to</p>}
      <div className="swiped">
        <button
          type="button"
          className="button new-group-button"
          aria-label="Create Group"
          onClick={() => happened({ kind: "panel_tapped", opens: "new_group" })}
        >
          <NewGroupIcon />
        </button>
        {others.map((group) => (
          <button
            key={group.id}
            type="button"
            className="button"
            onClick={() => happened({ kind: "group_chosen", group })}
          >
            {group.name}
          </button>
        ))}
      </div>
    </>
  );
}
