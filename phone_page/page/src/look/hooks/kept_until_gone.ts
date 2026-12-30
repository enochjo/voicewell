import { useRef, useState } from "react";

export function useKeptUntilGone<Shown>(now: Shown | null): readonly [kept: Shown | null, gone: () => void] {
  const kept = useRef(now);
  const [, redraw] = useState(0);
  if (now !== null) {
    kept.current = now;
  }
  const gone = () => {
    kept.current = null;
    redraw((count) => count + 1);
  };
  return [kept.current, gone];
}
