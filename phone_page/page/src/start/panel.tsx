// The one panel under a place's sentence. Its surface moves to the height of what it now holds, while that fades in over
// what it held. Its look is panel.css.
import { type ReactNode, useLayoutEffect, useRef } from "react";
import { GIVES_WAY, TAKES_OVER, type Timed, useChanged, useFolds, useSent } from "../look/motion";
import "./panel.css";

/** The panel, `open` on one of the things it `holds`, by name, or shut on null. `chosen` holds the choice made in each
 * that offers one. */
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
  const was = useRef(open);
  const folds = useFolds(open, chosen);
  const swaps = open !== null && was.current !== null;
  // As it shrinks, it keeps the height it had and hangs higher, so its rounded end cuts off what it held.
  const hung = (up: number, tall: number) => {
    if (surface.current !== null && held.current !== null) {
      surface.current.style.height = up > 0 ? `${tall}px` : "";
      surface.current.style.transform = up > 0 ? `translateY(${-up}px)` : "";
      held.current.style.transform = up > 0 ? `translateY(${up}px)` : "";
    }
  };
  // How tall what it now holds makes it, however it is hung.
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
  const before = height();
  useLayoutEffect(() => {
    was.current = open;
    if (height() !== before) {
      hung(before - height(), before);
    }
  });
  useSent(
    () => [[surface.current, height(), held.current]],
    folds,
    () => hung(0, 0),
  );
  return (
    <div className="panel">
      <div className="panel-surface" ref={surface}>
        <div className="panel-held" ref={held}>
          {(Object.keys(holds) as Name[]).map((name) => (
            <Leaf key={name} open={name === open} fades={swaps ? (name === open ? TAKES_OVER : GIVES_WAY) : folds}>
              {holds[name]}
            </Leaf>
          ))}
        </div>
      </div>
    </div>
  );
}

// One thing the panel may hold.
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
  useChanged(leaf, "opacity", fades, [open]);
  return (
    <div className={open ? "panel-leaf open" : "panel-leaf"} ref={leaf} inert={!open}>
      {children}
    </div>
  );
}
