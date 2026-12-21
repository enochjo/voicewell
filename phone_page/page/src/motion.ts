// All motion on the Phone page: each a web animation timed by the motion tokens, or, for words typing in, motion by
// script; every one moves in the page's clock's time, so a clock that is stepped steps it.
import { type RefObject, useLayoutEffect, useRef } from "react";
import { type Clock, useClock } from "./clock";
import { tokenNumber } from "./token_values";

/** @public
 * How a motion eases: a springy one may go past its end and settle back, as a spring does; a snappy one never does;
 * the others ease gently in and out, slow down, or keep one speed.
 */
export type Eases = "springy" | "snappy" | "gently" | "slowing" | "steady";

/** A motion token of tokens.css, by name. */
export type MotionToken =
  | "--motion-grow"
  | "--motion-bar"
  | "--motion-cue"
  | "--motion-glow"
  | "--motion-fade-in"
  | "--motion-snap"
  | "--motion-words"
  | "--motion-morph"
  | "--motion-stripes"
  | "--motion-ready-fade"
  | "--motion-typing-letter"
  | "--motion-typing-catch-up"
  | "--motion-rise"
  | "--motion-glide";

/** How long a motion lasts and how long it waits first, as the motion tokens named add up, and how it eases. */
export interface Timed {
  readonly lasts: MotionToken;
  readonly waits: readonly MotionToken[];
  readonly eases: Eases;
}

/**
 * A property a motion that follows the page's own look moves: only these two, which the phone moves without laying the
 * page out again; anything else changes by fading a layer that shows it, or moving one.
 */
export type Moving = "opacity" | "transform";

// The easing token each way of easing reads.
const EASING: Record<Eases, string> = {
  springy: "--spring",
  snappy: "--snap",
  gently: "--ease-gently",
  slowing: "--ease-slowing",
  steady: "--ease-steady",
};

/** @public What a motion for good is named, so a check can tell it from motion that ends, each named by how it eases.
 */
export const FOR_GOOD = "endless";

/**
 * Moves `element` through `keyframes`, timed as `timed` says by the tokens as they apply at `element`, on `clock`,
 * then shows it as its own style does, which must be the last keyframe. Ends once it has.
 */
export function moved(clock: Clock, element: HTMLElement, keyframes: Keyframe[], timed: Timed): Promise<void> {
  return animated(clock, element, keyframes, timed, "ends").finished.then(() => undefined);
}

/**
 * Moves `element` from `from` into how it is drawn now, as `timed` says, once, as it is first drawn; its look must not
 * change while it moves.
 */
export function useCameIn(element: RefObject<HTMLElement | null>, from: Keyframe, timed: Timed): void {
  const clock = useClock();
  useLayoutEffect(() => {
    const drawn = element.current;
    if (drawn !== null) {
      animated(clock, drawn, [from, lookOf(drawn, Object.keys(from) as Moving[])], timed, "ends");
    }
  }, []);
}

/**
 * Moves `properties` of `element`, from where they were to where its look now puts them, each time any of `changes`
 * changes, as `timed` says; at once, while it is null.
 */
export function useChanged(
  element: RefObject<HTMLElement | null>,
  properties: readonly Moving[],
  timed: Timed | null,
  changes: readonly unknown[],
): void {
  useFollowed(element, properties, timed, changes, "ends");
}

/**
 * Moves `properties` of `element` from where they were to where its look now puts them, each time any of `changes`
 * changes, as `timed` says, as one stretch of what moves for good; it never keeps the page from standing still.
 */
export function useMovedOnward(
  element: RefObject<HTMLElement | null>,
  properties: readonly Moving[],
  timed: Timed,
  changes: readonly unknown[],
): void {
  useFollowed(element, properties, timed, changes, "for good");
}

/**
 * Moves `element` through `keyframes` over and over, as `timed` says, for as long as it is drawn and `going`; stopped,
 * it holds still where it is. It never keeps the page from standing still.
 */
export function useLooped(
  element: RefObject<HTMLElement | null>,
  keyframes: Keyframe[],
  timed: Timed,
  going: boolean,
): void {
  const clock = useClock();
  const loop = useRef<{ readonly animation: Animation; readonly stop: () => void } | null>(null);
  useLayoutEffect(() => {
    const drawn = element.current;
    if (drawn !== null) {
      const animation = animate(drawn, keyframes, timed, Number.POSITIVE_INFINITY, FOR_GOOD);
      loop.current = {
        animation,
        stop: clock.drives(animation, "for good"),
      };
    }
    return () => loop.current?.stop();
  }, []);
  useLayoutEffect(() => {
    if (!going && loop.current !== null) {
      loop.current.stop();
      loop.current.animation.pause();
    }
  }, [going]);
}

/**
 * Calls `drawn` as each frame is drawn over `seconds`, with how far through them it is, from 0 to 1, for what moves by
 * script; 1 is drawn last. Stops early when the function returned is called.
 */
export function scripted(clock: Clock, seconds: number, drawn: (through: number) => void): () => void {
  const start = clock.now();
  const stop = clock.frames((now) => {
    const through = seconds === 0 ? 1 : Math.min(1, (now - start) / seconds);
    drawn(through);
    if (through === 1) {
      stop();
    }
  });
  return stop;
}

// What moves `properties` of `element` each time `changes` change, from where they were drawn to where its look now
// puts them: stopping whatever of its own still moves them first, so it starts from where that left them.
function useFollowed(
  element: RefObject<HTMLElement | null>,
  properties: readonly Moving[],
  timed: Timed | null,
  changes: readonly unknown[],
  lasts: "ends" | "for good",
): void {
  const clock = useClock();
  const was = useRef<Keyframe | null>(null);
  const moving = useRef<Animation | null>(null);
  useLayoutEffect(() => {
    const drawn = element.current;
    if (drawn === null) {
      return;
    }
    // Once at its end, it shows the look it moved to, which may have changed since.
    const still = (moving.current?.effect?.getComputedTiming().progress ?? null) === null;
    const from = still ? was.current : lookOf(drawn, properties);
    moving.current?.cancel();
    moving.current = null;
    const to = lookOf(drawn, properties);
    was.current = to;
    if (from !== null && timed !== null && properties.some((property) => from[property] !== to[property])) {
      moving.current = animated(clock, drawn, [from, to], timed, lasts);
    }
  }, changes);
}

// How `element` is drawn now, as `properties` of it.
function lookOf(element: HTMLElement, properties: readonly Moving[]): Keyframe {
  const style = getComputedStyle(element);
  return Object.fromEntries(properties.map((property) => [property, style[property]]));
}

// Sets off `element` moving through `keyframes`, once, as `timed` says, in `clock`'s time.
function animated(
  clock: Clock,
  element: HTMLElement,
  keyframes: Keyframe[],
  timed: Timed,
  lasts: "ends" | "for good",
): Animation {
  const animation = animate(element, keyframes, timed, 1, lasts === "ends" ? timed.eases : FOR_GOOD);
  const stop = clock.drives(animation, lasts);
  void animation.finished.then(stop, stop);
  return animation;
}

// Named by its easing, or as moving for good, so a check can tell a springy motion's overshoot from a fault, and what
// ends from what doesn't; it shows its first keyframe while it waits.
function animate(element: HTMLElement, keyframes: Keyframe[], timed: Timed, iterations: number, id: string): Animation {
  return element.animate(keyframes, {
    duration: tokenNumber(element, timed.lasts),
    delay: timed.waits.reduce((sum, token) => sum + tokenNumber(element, token), 0),
    easing: getComputedStyle(element).getPropertyValue(EASING[timed.eases]).trim(),
    fill: "backwards",
    iterations,
    id,
  });
}
