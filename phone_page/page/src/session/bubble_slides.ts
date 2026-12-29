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

type Places = ReadonlyMap<HTMLElement, DOMRect>;

const placesOf = (parts: readonly HTMLElement[]): Places =>
  new Map(parts.map((part) => [part, part.getBoundingClientRect()]));

function roomHeldUnder(bubble: HTMLElement, high: number): () => void {
  bubble.style.setProperty("margin-bottom", `${high}px`, "important");
  return () => bubble.style.removeProperty("margin-bottom");
}

export function slidesAsItChanges(bubble: HTMLElement, timed: Timed, changes: () => void): void {
  const slide = slidesFrom(bubble);
  changes();
  slide(timed);
}

export function slidesFrom(bubble: HTMLElement): (timed: Timed) => void {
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

const growing = ({ wide, high }: Size): readonly Keyframe[] => [
  { marginBottom: `${-high}px`, clipPath: `inset(0px 0px ${high}px ${wide}px)` },
  { marginBottom: "0px", clipPath: "inset(0px 0px 0px 0px)" },
];

function slideParts(bubble: HTMLElement, places: Places, timed: Timed): void {
  const parts = slidingIn(bubble);
  for (const part of parts) {
    sliding.get(part)?.cancel();
  }
  for (const [part, is] of placesOf(parts)) {
    const was = places.get(part) ?? is;
    const starts = getComputedStyle(part).direction === "rtl" ? "right" : "left";
    const off = was[starts] - is[starts];
    if (off !== 0) {
      sliding.set(part, startsNow(timed.plays(part, [{ left: `${off}px` }, { left: "0px" }], 1)));
    }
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
