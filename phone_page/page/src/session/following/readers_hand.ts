import { clock } from "../../world/clock";
import { hear } from "../../world/world";

const STILL_FOR_SECONDS = 0.2;
const BROWSERS_FRAMES = 2;

export interface ReadersHand {
  readonly isOn: () => boolean;
  readonly begins: () => void;
  readonly sizesChanged: () => void;
  readonly scrolled: () => "by the reader" | "by the browser";
  readonly stop: () => void;
}

export function readersHand(letGo: () => void): ReadersHand {
  let stopWaiting: (() => void) | null = null;
  let stopCounting: (() => void) | null = null;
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
  const sizesChanged = () => {
    let framesLeft = BROWSERS_FRAMES;
    stopCounting?.();
    stopCounting = clock.frames(() => {
      framesLeft -= 1;
      if (framesLeft === 0) {
        stopCounting?.();
        stopCounting = null;
      }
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
    begins: touched,
    sizesChanged,
    scrolled: () => {
      if (stopWaiting === null && stopCounting !== null) {
        return "by the browser";
      }
      touched();
      return "by the reader";
    },
    stop: () => {
      stopCounting?.();
      stopWaiting?.();
      unheard.abort();
    },
  };
}
