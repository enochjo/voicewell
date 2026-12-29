import { type ReactNode, useRef } from "react";
import type { OnceThere, Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { useUncovered } from "../look/hooks/uncovered";
import "./under.css";

export function Under({
  open,
  folds,
  foldedAway,
  children,
}: {
  readonly open: boolean;
  readonly folds: Timed;
  readonly foldedAway: OnceThere | null;
  readonly children: ReactNode;
}) {
  const under = useRef<HTMLDivElement>(null);
  const cut = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const uncovered = useUncovered(under, open);
  useSent(() => [{ part: cut.current, line: uncovered(), cuts: held.current }], folds, foldedAway);
  return (
    <div className="under-part" inert={!open} ref={under}>
      <div className="under-cut" ref={cut}>
        <div className="under-held" ref={held}>
          {children}
        </div>
      </div>
    </div>
  );
}
