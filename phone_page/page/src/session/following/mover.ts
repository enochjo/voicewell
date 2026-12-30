import { clock } from "../../world/clock";
import { hear } from "../../world/world";

const STILL_FOR_SECONDS = 0.2;
const BROWSERS_FRAMES = 2;

type Who = "the reader" | "nobody known";

interface Moving {
  readonly by: Who;
  readonly stopWaiting: () => void;
}

export interface Mover {
  readonly hasThePage: () => boolean;
  readonly readerAsks: () => void;
  readonly sizesChanged: () => void;
  readonly scrolled: () => Who | "the reader all along";
  readonly stop: () => void;
}

export function moverOf(leftAlone: () => void): Mover {
  let moving: Moving | null = null;
  let isTouched = false;
  let forgetSizes: (() => void) | null = null;
  const moves = (by: Who) => {
    moving?.stopWaiting();
    const stopWaiting = onceStill(() => {
      moving = null;
      if (!isTouched) {
        leftAlone();
      }
    });
    moving = { by, stopWaiting };
  };
  const goesOn = () => {
    if (moving !== null) {
      moves(moving.by);
    }
  };
  const readerMoves = () => moves("the reader");
  const unheard = new AbortController();
  const how = { passive: true, signal: unheard.signal };
  const lifted = ({ touches }: TouchEvent) => {
    isTouched = touches.length > 0;
    moves(moving?.by ?? "nobody known");
  };
  const touched = ({ target }: TouchEvent) => {
    isTouched = true;
    const under: GlobalEventHandlers | null =
      target instanceof HTMLElement || target instanceof SVGElement ? target : null;
    under?.addEventListener("touchend", lifted, how);
    under?.addEventListener("touchcancel", lifted, how);
  };
  hear("touchstart", touched, how);
  for (const moved of ["touchmove", "wheel", "keydown"] as const) {
    hear(moved, readerMoves, how);
  }
  hear("scroll", goesOn, how);
  return {
    hasThePage: () => moving !== null || isTouched,
    readerAsks: readerMoves,
    sizesChanged: () => {
      let framesLeft = BROWSERS_FRAMES;
      forgetSizes?.();
      const stopFrames = clock.frames(() => {
        framesLeft -= 1;
        if (framesLeft === 0) {
          forgetSizes?.();
        }
      });
      forgetSizes = () => {
        stopFrames();
        forgetSizes = null;
      };
    },
    scrolled: () => {
      const was = moving?.by;
      if (was !== "the reader" && forgetSizes !== null) {
        forgetSizes();
        moves("nobody known");
        return "nobody known";
      }
      readerMoves();
      return was === "nobody known" ? "the reader all along" : "the reader";
    },
    stop: () => {
      forgetSizes?.();
      moving?.stopWaiting();
      unheard.abort();
    },
  };
}

function onceStill(then: () => void): () => void {
  let stop = clock.after(STILL_FOR_SECONDS, () => {
    stop = clock.frames(() => {
      stop();
      then();
    });
  });
  return () => stop();
}
