import { useLayoutEffect, useRef } from "react";
import type { Timed } from "./looks";

export function useLastDrawn<Drawn>(now: Drawn): Drawn {
  const last = useRef(now);
  const before = last.current;
  useLayoutEffect(() => {
    last.current = now;
  });
  return before;
}

export function useTimedSince<Drawn>(now: Drawn, timed: (before: Drawn) => Timed | null): Timed | null {
  return timed(useLastDrawn(now));
}
