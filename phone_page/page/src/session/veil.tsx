import { type Ref, type RefObject, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import { timed } from "../look/motion";
import "./veil.css";

const DIMS = timed("--motion-fold", "gently");
const PERCENT = 100;

export interface Dimming {
  readonly veil: RefObject<HTMLButtonElement | null>;
  readonly at: (share: number) => void;
  readonly letGo: () => void;
}

export function useDimming(shows: boolean): Dimming {
  const page = useRef(document.documentElement);
  const veil = useRef<HTMLButtonElement>(null);
  const lies = useChanged(veil, { look: "opacity", ...DIMS }, shows);
  const pagesOwn = useChanged(page, { look: "backgroundColor", ...DIMS }, shows);
  return {
    veil,
    at: (share) => {
      lies.at(`${share}`);
      pagesOwn.at(`color-mix(in srgb, var(--page-dimmed) ${share * PERCENT}%, var(--page))`);
    },
    letGo: () => {
      lies.letGo();
      pagesOwn.letGo();
    },
  };
}

export function Veil({
  shows,
  tapped,
  veil,
}: {
  readonly shows: boolean;
  readonly tapped: () => void;
  readonly veil: Ref<HTMLButtonElement>;
}) {
  return (
    <button
      type="button"
      className={shows ? "veil shows" : "veil"}
      aria-label="Close"
      inert={!shows}
      onClick={tapped}
      ref={veil}
    />
  );
}
