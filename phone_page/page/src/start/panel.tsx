import { type ReactNode, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import { useLastDrawn } from "../look/hooks/last_drawn";
import type { Timed } from "../look/hooks/looks";
import { useResized } from "../look/hooks/resized";
import { useSent } from "../look/hooks/sent";
import { GIVES_WAY, TAKES_OVER, useFolds } from "../look/motion";
import "./panel.css";

export function Panel<Name extends string>({
  open,
  holds,
  chosen,
}: {
  readonly open: Name | null;
  readonly holds: Readonly<Record<Name, ReactNode>>;
  readonly chosen: Partial<Readonly<Record<Name, string | number | null>>>;
}) {
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const was = useLastDrawn(open);
  const folds = useFolds(open, chosen);
  const swaps = open !== null && was !== null;
  const hung = (up: number, tall: number) => {
    if (surface.current !== null && held.current !== null) {
      surface.current.style.height = up > 0 ? `${tall}px` : "";
      surface.current.style.transform = up > 0 ? `translateY(${-up}px)` : "";
      held.current.style.transform = up > 0 ? `translateY(${up}px)` : "";
    }
  };
  const height = () => {
    const { current } = surface;
    if (current === null) {
      return 0;
    }
    const laidOut = current.style.height;
    current.style.height = "";
    const own = current.offsetHeight;
    current.style.height = laidOut;
    return own;
  };
  useResized(height, (before, now) => hung(before - now, before));
  useSent(
    () => [[surface.current, height(), held.current]],
    folds,
    () => hung(0, 0),
  );
  const leaves: ReactNode[] = [];
  for (const name in holds) {
    const swap = name === open ? TAKES_OVER : GIVES_WAY;
    leaves.push(
      <Leaf key={name} open={name === open} fades={swaps ? swap : folds}>
        {holds[name]}
      </Leaf>,
    );
  }
  return (
    <div className="panel">
      <div className="panel-surface" ref={surface}>
        <div className="panel-held" ref={held}>
          {leaves}
        </div>
      </div>
    </div>
  );
}

function Leaf({
  open,
  fades,
  children,
}: {
  readonly open: boolean;
  readonly fades: Timed;
  readonly children: ReactNode;
}) {
  const leaf = useRef<HTMLDivElement>(null);
  useChanged(leaf, { look: "opacity", ...fades }, open, null);
  return (
    <div className={open ? "panel-leaf open" : "panel-leaf"} ref={leaf} inert={!open}>
      {children}
    </div>
  );
}
