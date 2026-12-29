import type { Timed } from "../look/hooks/looks";
import { clock } from "../world/clock";
import { slidingIn } from "./session_parts";

interface Size {
  readonly wide: number;
  readonly high: number;
}

type Places = ReadonlyMap<HTMLElement, DOMRect>;

const placesOf = (parts: readonly HTMLElement[]): Places =>
  new Map(parts.map((part) => [part, part.getBoundingClientRect()]));

function startsNow(motion: Animation): Animation {
  motion.startTime = document.timeline.currentTime;
  return motion;
}

function roomHeldUnder(bubble: HTMLElement, high: number): () => void {
  bubble.style.setProperty("margin-bottom", `${high}px`, "important");
  return () => bubble.style.removeProperty("margin-bottom");
}

function startsOff(part: HTMLElement, { was, is }: { readonly was: DOMRect; readonly is: DOMRect }): number {
  const starts = getComputedStyle(part).direction === "rtl" ? "right" : "left";
  return was[starts] - is[starts];
}

const growing = ({ wide, high }: Size): readonly Keyframe[] => [
  { marginBottom: `${-high}px`, clipPath: `inset(0px 0px ${high}px ${wide}px)` },
  { marginBottom: "0px", clipPath: "inset(0px 0px 0px 0px)" },
];

export interface BubbleSlides {
  readonly slidesFrom: (bubble: HTMLElement) => (timed: Timed) => void;
  readonly slidesAsItChanges: (bubble: HTMLElement, timed: Timed, changes: () => void) => void;
  readonly stillToGo: (bubble: Element) => Size;
  readonly whileItSlides: (bubble: Element, slid: () => void) => () => void;
}

export function bubbleSlides(): BubbleSlides {
  const outlines = new WeakMap<Element, Size & { readonly motion: Animation }>();
  const sliding = new WeakMap<HTMLElement, Animation>();

  function slideParts(bubble: HTMLElement, places: Places, timed: Timed): void {
    const parts = slidingIn(bubble);
    for (const part of parts) {
      sliding.get(part)?.cancel();
    }
    for (const [part, is] of placesOf(parts)) {
      const off = startsOff(part, { was: places.get(part) ?? is, is });
      if (off !== 0) {
        sliding.set(part, startsNow(timed.plays(part, [{ left: `${off}px` }, { left: "0px" }], 1)));
      }
    }
  }

  function slidesFrom(bubble: HTMLElement): (timed: Timed) => void {
    const { width, height } = bubble.getBoundingClientRect();
    const late = stillToGo(bubble);
    const places = placesOf(slidingIn(bubble));
    const letGoOfRoom = roomHeldUnder(bubble, height);
    return (timed) => {
      const now = bubble.getBoundingClientRect();
      const [wide, high] = [now.width - width, now.height - height];
      if (wide !== 0 || high !== 0) {
        const outline = { wide: wide + late.wide, high: high + late.high };
        outlines.set(bubble, { ...outline, motion: startsNow(timed.plays(bubble, growing(outline), 1)) });
        slideParts(bubble, places, timed);
      }
      letGoOfRoom();
    };
  }

  function slidesAsItChanges(bubble: HTMLElement, timed: Timed, changes: () => void): void {
    const slide = slidesFrom(bubble);
    changes();
    slide(timed);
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
  return { slidesFrom, slidesAsItChanges, stillToGo, whileItSlides };
}
