import type { Timed } from "../look/hooks/looks";
import { clock } from "../world/clock";

interface Size {
  readonly wide: number;
  readonly high: number;
}

interface Stood {
  readonly left: number;
  readonly down: number;
  readonly high: number;
}

export type Places = ReadonlyMap<HTMLElement, Stood>;

function startsNow(motion: Animation): Animation {
  motion.startTime = document.timeline.currentTime;
  return motion;
}

export function placesIn(around: HTMLElement, parts: readonly HTMLElement[]): Places {
  const from = around.getBoundingClientRect().top;
  return new Map(
    parts.map((part) => {
      const { left, top, height } = part.getBoundingClientRect();
      return [part, { left, down: top - from, high: height }];
    }),
  );
}

export interface BubbleSlides {
  readonly settledIn: (around: HTMLElement, parts: readonly HTMLElement[]) => Places;
  readonly slideFrom: (part: HTMLElement, left: number, timed: Timed) => void;
  readonly slidesFrom: (bubble: HTMLElement, parts: readonly HTMLElement[]) => (timed: Timed) => void;
  readonly stillToGo: (bubble: Element) => Size;
  readonly whileItSlides: (bubble: Element, slid: () => void) => () => void;
}

export function bubbleSlides(): BubbleSlides {
  const outlines = new WeakMap<Element, Size & { readonly motion: Animation }>();
  const sliding = new WeakMap<HTMLElement, Animation>();

  function settledIn(around: HTMLElement, parts: readonly HTMLElement[]): Places {
    for (const part of parts) {
      sliding.get(part)?.cancel();
    }
    return placesIn(around, parts);
  }

  function slideFrom(part: HTMLElement, left: number, timed: Timed): void {
    if (left !== 0) {
      const rests = part.style.left === "" ? 0 : Number.parseFloat(part.style.left);
      sliding.set(part, startsNow(timed.plays(part, [{ left: `${rests + left}px` }, { left: `${rests}px` }], 1)));
    }
  }

  function slidesFrom(bubble: HTMLElement, parts: readonly HTMLElement[]): (timed: Timed) => void {
    const { width, height } = bubble.getBoundingClientRect();
    const late = stillToGo(bubble);
    const places = placesIn(bubble, parts);
    return (timed) => {
      const now = bubble.getBoundingClientRect();
      if (now.width === width && now.height === height) {
        return;
      }
      const motion = startsNow(timed.plays(bubble, [{ left: "0px" }, { left: "0px" }], 1));
      outlines.set(bubble, { wide: now.width - width + late.wide, high: now.height - height + late.high, motion });
      for (const [part, { left }] of settledIn(bubble, parts)) {
        slideFrom(part, (places.get(part)?.left ?? left) - left, timed);
      }
    };
  }

  function stillToGo(bubble: Element): Size {
    const outline = outlines.get(bubble);
    if (outline === undefined) {
      return { wide: 0, high: 0 };
    }
    const left = 1 - (outline.motion.effect?.getComputedTiming().progress ?? 1);
    return { wide: outline.wide * left, high: outline.high * left };
  }

  function whileItSlides(bubble: Element, slid: () => void): () => void {
    const slides = () => outlines.get(bubble)?.motion.playState === "running";
    if (!slides()) {
      return () => undefined;
    }
    const stop = clock.frames(() => {
      slid();
      if (!slides()) {
        stop();
      }
    });
    return stop;
  }
  return { settledIn, slideFrom, slidesFrom, stillToGo, whileItSlides };
}
