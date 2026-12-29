import { useRef } from "react";

interface EachKept<Kind, Shown> {
  readonly kept: ReadonlyMap<Kind, Shown>;
  readonly gone: (kind: Kind) => void;
}

export function useEachKeptUntilGone<Kind, Shown>(
  now: ReadonlyMap<Kind, Shown>,
  drawAgain: () => void,
): EachKept<Kind, Shown> {
  const all = useRef(now);
  all.current = new Map([...all.current, ...now]);
  return {
    kept: all.current,
    gone: (kind) => {
      all.current = new Map([...all.current].filter(([each]) => each !== kind));
      drawAgain();
    },
  };
}
