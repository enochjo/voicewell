import { clock } from "../world/clock";
import { hear } from "../world/world";

const STILL_FOR_SECONDS = 0.2;

export interface ReadersHand {
  readonly isOn: () => boolean;
  readonly stop: () => void;
}

export function readersHand(letGo: () => void): ReadersHand {
  let stopWaiting: (() => void) | null = null;
  const touched = () => {
    stopWaiting?.();
    stopWaiting = clock.after(STILL_FOR_SECONDS, () => {
      stopWaiting = clock.frames(() => {
        stopWaiting?.();
        stopWaiting = null;
        letGo();
      });
    });
  };
  const unheard = new AbortController();
  for (const touch of ["touchmove", "wheel", "keydown"] as const) {
    hear(touch, touched, { passive: true, signal: unheard.signal });
  }
  hear(
    "scroll",
    () => {
      if (stopWaiting !== null) {
        touched();
      }
    },
    { passive: true, signal: unheard.signal },
  );
  return {
    isOn: () => stopWaiting !== null,
    stop: () => {
      stopWaiting?.();
      unheard.abort();
    },
  };
}
