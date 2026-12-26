import { useRef, useState } from "react";
import type { Arrival } from "./hooks/came_in";
import { useLastDrawn } from "./hooks/last_drawn";
import type { Timed } from "./hooks/looks";
import { type MotionToken, MS_PER_SECOND, motionTime } from "./token_values";

type EaseToken = `--ease-${string}`;

type Lasts = MotionToken | number;

export const timed = (lasts: Lasts, eases: EaseToken): Timed => timedAfter({ waits: 0, lasts }, eases);

export function timedAfter(
  { waits, lasts }: { readonly waits: Lasts; readonly lasts: Lasts },
  eases: EaseToken,
): Timed {
  return {
    plays: (element, keyframes, times) =>
      element.animate([...keyframes], {
        duration: motionTime(lasts) * MS_PER_SECOND,
        delay: motionTime(waits) * MS_PER_SECOND,
        fill: "backwards",
        easing: getComputedStyle(element).getPropertyValue(eases).trim(),
        iterations: times,
      }),
  };
}

export const FOLDS = timed("--motion-fold", "--ease-folding");

export const TURNS = timed("--motion-turn", "--ease-gently");

export const GIVES_WAY = timed("--motion-give-way", "--ease-gently");
export const TAKES_OVER = timedAfter({ waits: "--motion-overlap", lasts: "--motion-take-over" }, "--ease-gently");

export const FADES_IN: Arrival = {
  from: { opacity: "var(--fade-in-from)" },
  ...timed("--motion-fade-in", "--ease-slowing"),
};

const FOLDS_ONCE_CHOSEN = timedAfter({ waits: "--motion-chosen", lasts: "--motion-fold" }, "--ease-folding");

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
