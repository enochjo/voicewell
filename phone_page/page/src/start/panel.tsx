import { type ReactNode, type RefObject, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import { useTimedSince } from "../look/hooks/last_drawn";
import { onceThere, type Timed } from "../look/hooks/looks";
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
  const folds = useFolds(open, chosen);
  const foldsAlone = useTimedSince(open, (was) => (open !== null && was !== null ? null : folds));
  const height = () => (surface.current === null ? 0 : ownHeight(surface.current));
  useResized(height, ({ before, now }) => hang({ surface, held }, { up: before - now, tall: before }));
  useSent(
    () => [{ part: surface.current, line: height(), cuts: held.current }],
    folds,
    onceThere(() => hang({ surface, held }, { up: 0, tall: 0 })),
  );
  return (
    <div className="panel">
      <div className="panel-room">
        <div className="panel-surface" ref={surface}>
          <div className="panel-held" ref={held}>
            {Object.entries<ReactNode>(holds).map(([name, leaf]) => {
              const swap = name === open ? TAKES_OVER : GIVES_WAY;
              return (
                <Leaf key={name} open={name === open} fades={foldsAlone ?? swap}>
                  {leaf}
                </Leaf>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

interface PanelDrawn {
  readonly surface: RefObject<HTMLElement | null>;
  readonly held: RefObject<HTMLElement | null>;
}

function ownHeight(surface: HTMLElement): number {
  const laidOut = surface.style.height;
  surface.style.height = "";
  const own = surface.offsetHeight;
  surface.style.height = laidOut;
  return own;
}

function hang({ surface, held }: PanelDrawn, { up, tall }: { readonly up: number; readonly tall: number }): void {
  if (surface.current !== null && held.current !== null) {
    surface.current.style.height = up > 0 ? `${tall}px` : "";
    surface.current.style.transform = up > 0 ? `translateY(${-up}px)` : "";
    held.current.style.transform = up > 0 ? `translateY(${up}px)` : "";
  }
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
  useChanged(leaf, { look: "opacity", ...fades, there: null }, open);
  return (
    <div className={open ? "panel-leaf open" : "panel-leaf"} ref={leaf} inert={!open}>
      {children}
    </div>
  );
}
