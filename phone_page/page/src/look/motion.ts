import type { Arrival } from "./hooks/came_in";
import { useLastDrawn } from "./hooks/last_drawn";
import type { Timed } from "./hooks/looks";
import { type MotionToken, MS_PER_SECOND, motionTime, moving } from "./token_values";

type EaseToken = `--ease-${string}`;

interface Seconds {
  readonly waits: number;
  readonly lasts: number;
}

const timing = (seconds: () => Seconds, eases: EaseToken): Timed => ({
  plays: (element, keyframes, times) => {
    const { waits, lasts } = seconds();
    return element.animate([...keyframes], {
      duration: lasts * MS_PER_SECOND,
      delay: waits * MS_PER_SECOND,
      fill: "backwards",
      easing: getComputedStyle(element).getPropertyValue(eases).trim(),
      iterations: times,
    });
  },
});

export const timed = (lasts: MotionToken, eases: EaseToken): Timed =>
  timing(() => ({ waits: 0, lasts: motionTime(lasts) }), eases);

export const asLongAs = (seconds: number, eases: EaseToken): Timed =>
  timing(() => ({ waits: 0, lasts: moving(seconds) }), eases);

interface Waits {
  readonly waits: MotionToken;
  readonly lasts: MotionToken;
}

export const timedAfter = ({ waits, lasts }: Waits, eases: EaseToken): Timed =>
  timing(() => ({ waits: motionTime(waits), lasts: motionTime(lasts) }), eases);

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
