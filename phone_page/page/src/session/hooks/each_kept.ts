import { useRef } from "react";
import { type OnceThere, onceThere } from "../../look/hooks/looks";

interface StillDrawn<Shown> {
  readonly shown: Shown;
  readonly leaves: boolean;
}

interface EachKept<Kind, Shown> {
  readonly kept: ReadonlyMap<Kind, StillDrawn<Shown>>;
  readonly gone: (kind: Kind) => OnceThere;
}

export function useEachKeptUntilGone<Kind, Shown>(
  now: ReadonlyMap<Kind, Shown>,
  drawAgain: () => void,
): EachKept<Kind, Shown> {
  const all = useRef(now);
  all.current = new Map([...all.current, ...now]);
  return {
    kept: new Map([...all.current].map(([kind, shown]) => [kind, { shown, leaves: !now.has(kind) }])),
    gone: (kind) =>
      onceThere(() => {
        all.current = new Map([...all.current].filter(([each]) => each !== kind));
        drawAgain();
      }),
  };
}
