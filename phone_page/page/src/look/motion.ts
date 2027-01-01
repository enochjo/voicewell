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
const GIVES_WAY_ONCE_CHOSEN = timedAfter({ waits: "--motion-chosen", lasts: "--motion-give-way" }, "--ease-gently");
const TAKES_OVER_ONCE_CHOSEN = timedAfter({ waits: "--motion-chosen", lasts: "--motion-take-over" }, "--ease-gently");

export interface Folding {
  readonly folds: Timed;
  readonly givesWay: Timed;
  readonly takesOver: Timed;
}

const AT_ONCE: Folding = { folds: FOLDS, givesWay: GIVES_WAY, takesOver: TAKES_OVER };
const ONCE_CHOSEN: Folding = {
  folds: FOLDS_ONCE_CHOSEN,
  givesWay: GIVES_WAY_ONCE_CHOSEN,
  takesOver: TAKES_OVER_ONCE_CHOSEN,
};

export function useFolding<Name extends string>(
  open: Name | null,
  chosen: Partial<Readonly<Record<Name, string | number | null>>>,
): Folding {
  const last = useLastDrawn({ open, chosen });
  return last.open !== null && last.open !== open && last.chosen[last.open] !== chosen[last.open]
    ? ONCE_CHOSEN
    : AT_ONCE;
}
