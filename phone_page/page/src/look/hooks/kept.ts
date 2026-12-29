import { useRef } from "react";
import { type OnceThere, onceThere } from "./looks";

export function useLastShown<Shown>(now: Shown | null): Shown | null {
  const last = useRef(now);
  if (now !== null) {
    last.current = now;
  }
  return last.current;
}

export function useKeptUntilGone<Shown>(
  now: Shown | null,
  drawAgain: () => void,
): { readonly kept: Shown | null; readonly gone: OnceThere } {
  const kept = useRef(now);
  if (now !== null) {
    kept.current = now;
  }
  const gone = onceThere(() => {
    kept.current = null;
    drawAgain();
  });
  return { kept: kept.current, gone };
}
