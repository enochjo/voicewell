import type { Timed } from "../look/hooks/looks";
import { clock } from "../world/clock";
import { slidingIn } from "./session_parts";

interface Size {
  readonly wide: number;
  readonly high: number;
}

const outlines = new WeakMap<Element, Size & { readonly motion: Animation }>();
const sliding = new WeakMap<HTMLElement, Animation>();

function startsNow(motion: Animation): Animation {
  motion.startTime = document.timeline.currentTime;
  return motion;
}

function leftsOf(parts: readonly HTMLElement[]): ReadonlyMap<HTMLElement, number> {
  return new Map(parts.map((part) => [part, part.getBoundingClientRect().left]));
}

function slideFrom(part: HTMLElement, left: number, timed: Timed): void {
  if (left !== 0) {
    sliding.set(part, startsNow(timed.plays(part, [{ left: `${left}px` }, { left: "0px" }], 1)));
  }
}

function roomHeldUnder(bubble: HTMLElement, high: number): () => void {
  bubble.style.setProperty("margin-bottom", `${high}px`, "important");
  return () => bubble.style.removeProperty("margin-bottom");
}

export function slidesFrom(bubble: HTMLElement): (timed: Timed) => void {
  const { width, height } = bubble.getBoundingClientRect();
  const late = stillToGo(bubble);
  const lefts = leftsOf(slidingIn(bubble));
  const letGoOfRoom = roomHeldUnder(bubble, height);
  return (timed) => {
    const now = bubble.getBoundingClientRect();
    const [wide, high] = [now.width - width, now.height - height];
    if (wide !== 0 || high !== 0) {
      const outline = { wide: wide + late.wide, high: high + late.high };
      const rides = [{ marginBottom: `${-outline.high}px` }, { marginBottom: "0px" }];
      outlines.set(bubble, { ...outline, motion: startsNow(timed.plays(bubble, rides, 1)) });
      slideParts(bubble, lefts, timed);
    }
    letGoOfRoom();
  };
}

function slideParts(bubble: HTMLElement, lefts: ReadonlyMap<HTMLElement, number>, timed: Timed): void {
  const parts = slidingIn(bubble);
  for (const part of parts) {
    sliding.get(part)?.cancel();
  }
  for (const [part, left] of leftsOf(parts)) {
    slideFrom(part, (lefts.get(part) ?? left) - left, timed);
  }
}

export function stillToGo(bubble: Element): Size {
  const outline = outlines.get(bubble);
  if (outline === undefined) {
    return { wide: 0, high: 0 };
  }
  const left = 1 - (outline.motion.effect?.getComputedTiming().progress ?? 1);
  return { wide: outline.wide * left, high: outline.high * left };
}

export function whileItSlides(bubble: Element, slid: () => void): () => void {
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
