import { useRef } from "react";
import { type OnceThere, onceThere } from "../../look/hooks/looks";

interface EachKept<Kind, Shown> {
  readonly kept: ReadonlyMap<Kind, Shown>;
  readonly gone: (kind: Kind) => OnceThere;
}

export function useEachKeptUntilGone<Kind, Shown>(
  now: ReadonlyMap<Kind, Shown>,
  drawAgain: () => void,
): EachKept<Kind, Shown> {
  const all = useRef(now);
  all.current = new Map([...all.current, ...now]);
  return {
    kept: all.current,
    gone: (kind) =>
      onceThere(() => {
        all.current = new Map([...all.current].filter(([each]) => each !== kind));
        drawAgain();
      }),
  };
}
