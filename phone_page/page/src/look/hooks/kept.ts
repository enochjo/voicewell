import { useRef } from "react";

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
): readonly [kept: Shown | null, gone: () => void] {
  const kept = useRef(now);
  if (now !== null) {
    kept.current = now;
  }
  const gone = () => {
    kept.current = null;
    drawAgain();
  };
  return [kept.current, gone];
}
