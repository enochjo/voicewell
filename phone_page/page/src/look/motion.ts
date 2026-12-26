import { useRef, useState } from "react";
import type { Arrival } from "./hooks/came_in";
import { useLastDrawn } from "./hooks/last_drawn";
import type { Timed } from "./hooks/looks";
import { type MotionToken, MS_PER_SECOND, motionTime } from "./token_values";

type Eases = "folding" | "gently" | "slowing" | "steady" | "growing" | "let-go" | "unrolling";

export function timed(lasts: MotionToken | number, eases: Eases, waits: MotionToken | null = null): Timed {
  return {
    plays: (element, keyframes, times = 1) =>
      element.animate(keyframes, {
        duration: motionTime(lasts) * MS_PER_SECOND,
        delay: waits === null ? 0 : motionTime(waits) * MS_PER_SECOND,
        fill: "backwards",
        easing: getComputedStyle(element).getPropertyValue(`--ease-${eases}`).trim(),
        iterations: times,
      }),
  };
}

export const FOLDS = timed("--motion-fold", "folding");

export const TURNS = timed("--motion-turn", "gently");

export const GIVES_WAY = timed("--motion-give-way", "gently");
export const TAKES_OVER = timed("--motion-take-over", "gently", "--motion-overlap");

export const FADES_IN: Arrival = {
  from: { opacity: "var(--fade-in-from)" },
  ...timed("--motion-fade-in", "slowing"),
};

const FOLDS_ONCE_CHOSEN = timed("--motion-fold", "folding", "--motion-chosen");

export function useFolds<Name extends string>(
  open: Name | null,
  chosen: Partial<Readonly<Record<Name, string | number | null>>>,
): Timed {
  const last = useLastDrawn({ open, chosen });
  return open === null && last.open !== null && last.chosen[last.open] !== chosen[last.open]
    ? FOLDS_ONCE_CHOSEN
    : FOLDS;
}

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
