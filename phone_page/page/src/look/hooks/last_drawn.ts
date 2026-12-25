import { useLayoutEffect, useRef } from "react";

export function useLastDrawn<Drawn>(now: Drawn): Drawn {
  const last = useRef(now);
  const before = last.current;
  useLayoutEffect(() => {
    last.current = now;
  });
  return before;
}
