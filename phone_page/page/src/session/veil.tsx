// What dims the page under anything open over it. Safari cuts off whatever is pinned to the screen in a hard line at the
// clock and at its controls (ADR 0194), so the veil lies on the page itself. Past the page's ends only the page's own
// colour shows, so that dims too. Its look is veil.css.
import { type Ref, useImperativeHandle, useLayoutEffect, useRef } from "react";
import { type Timed, useChanged } from "../look/motion";
import "./veil.css";

const DIMS: Timed = { lasts: "--motion-fold", eases: "gently" };
const PERCENT = 100;

/** Lets a finger pulling something out over the page dim it as it goes. */
export interface Dimming {
  /** Dims the page by `share`, from 0, not at all, to 1, its most. */
  at(share: number): void;
  /** Lets it go, to dim fully or not at all, as `shows` then says. */
  letGo(): void;
}

/** Dims the page while it `shows`. A tap on it calls `tapped`. */
export function Veil({
  shows,
  tapped,
  dimming,
}: {
  readonly shows: boolean;
  readonly tapped: () => void;
  readonly dimming: Ref<Dimming>;
}) {
  const page = useRef(document.documentElement);
  const veil = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    page.current.classList.toggle("dimmed", shows);
    return () => page.current.classList.remove("dimmed");
  }, [shows]);
  const lies = useChanged(veil, "opacity", DIMS, [shows]);
  const pagesOwn = useChanged(page, "backgroundColor", DIMS, [shows]);
  useImperativeHandle(dimming, () => ({
    at: (share) => {
      lies.at(`${share}`);
      pagesOwn.at(`color-mix(in srgb, var(--page-dimmed) ${share * PERCENT}%, var(--page))`);
    },
    letGo: () => {
      lies.letGo();
      pagesOwn.letGo();
    },
  }));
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
