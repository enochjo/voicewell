import { type Ref, type RefObject, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import { timed } from "../look/motion";
import { usePage } from "../world/page_given";
import { asPercent } from "./share";
import "./veil.css";

const DIMS = timed("--motion-slide", "--ease-gently");

export interface Dimming {
  readonly veil: RefObject<HTMLButtonElement | null>;
  readonly at: (share: number) => void;
  readonly letGo: () => void;
}

export function useDimming(shows: boolean): Dimming {
  const page = useRef(document.documentElement);
  const veil = useRef<HTMLButtonElement>(null);
  const lies = useChanged(veil, { look: "opacity", ...DIMS, there: null }, shows);
  const pagesOwn = useChanged(page, { look: "backgroundColor", ...DIMS, there: null }, shows);
  return {
    veil,
    at: (share) => {
      lies.at(`${share}`);
      pagesOwn.at(`color-mix(in srgb, var(--page-dimmed) ${asPercent(share)}, var(--page))`);
    },
    letGo: () => {
      lies.letGo();
      pagesOwn.letGo();
    },
  };
}

export function Veil({ shows, veil }: { readonly shows: boolean; readonly veil: Ref<HTMLButtonElement> }) {
  const { happened } = usePage();
  return (
    <button
      type="button"
      className={shows ? "veil shows" : "veil"}
      aria-label="Close"
      inert={!shows}
      onClick={() => happened({ kind: "veil_tapped" })}
      ref={veil}
    />
  );
}
