// Motion on the Phone page. Each is a web animation timed by the motion tokens, in the page's clock's time, so stepping
// that clock steps it.
import { type RefObject, useLayoutEffect, useRef, useState } from "react";
import type { Clock } from "../world/clock";
import { useClock } from "../world/page_given";
import { type MotionToken, MS_PER_SECOND, motionTime } from "./token_values";

/** How a motion eases, each by the --ease- token of that name. None goes past its end. */
type Eases = "folding" | "gently" | "slowing" | "steady" | "growing" | "let-go" | "unrolling";

/** How a motion runs. */
export interface Timed {
  readonly lasts: MotionToken;
  /** What it waits first, if anything. */
  readonly waits?: MotionToken;
  readonly eases: Eases;
  /** Whether it is one stretch of what moves for good. The page counts as standing still around it. */
  readonly forGood?: true;
}

/** How anything folds open or shut. All of it shares this, so it moves together. */
export const FOLDS: Timed = { lasts: "--motion-fold", eases: "folding" };

/** How something small turns over, such as a switch or an arrow. */
export const TURNS: Timed = { lasts: "--motion-turn", eases: "gently" };

/** How one thing gives way to another in the same place. The first is almost gone before the second shows. */
export const GIVES_WAY: Timed = { lasts: "--motion-give-way", eases: "gently" };
export const TAKES_OVER: Timed = { lasts: "--motion-take-over", waits: "--motion-overlap", eases: "gently" };

/** How something comes into sight: from what look, and how it goes from there into its own. */
export interface Arrival extends Timed {
  readonly from: Keyframe;
}

/** How something that changed where it stands fades in. */
export const FADES_IN: Arrival = {
  from: { opacity: "var(--fade-in-from)" },
  lasts: "--motion-fade-in",
  eases: "slowing",
};

// What was chosen shows for a moment first.
const FOLDS_ONCE_CHOSEN: Timed = { ...FOLDS, waits: "--motion-chosen" };

/** How a list of things folds now, with one `open`, or none on null. `chosen` holds the choice made in each that offers
 * one, so shutting on a new choice shows it first. */
export function useFolds<Name extends string>(
  open: Name | null,
  chosen: Partial<Readonly<Record<Name, string | null>>>,
): Timed {
  const was = useRef({ open, chosen });
  const last = was.current;
  useLayoutEffect(() => {
    was.current = { open, chosen };
  });
  return open === null && last.open !== null && last.chosen[last.open] !== chosen[last.open]
    ? FOLDS_ONCE_CHOSEN
    : FOLDS;
}

// What a motion may move. The phone moves the first two without laying the page out again. The colour is only for the
// page's own background, which shows past the page's ends, where no layer reaches.
type Moving = "opacity" | "transform" | "backgroundColor";

/** Moves `element` into its own look when it is first drawn, as `arrival` says; not at all where that is null. Its look
 * must not change until it has arrived. */
export function useCameIn(element: RefObject<HTMLElement | null>, arrival: Arrival | null): void {
  const clock = useClock();
  useLayoutEffect(() => {
    const drawn = element.current;
    if (drawn !== null && arrival !== null) {
      const { from } = arrival;
      const to = Object.keys(from).map((moving) => [moving, lookOf(drawn, moving as Moving)]);
      animated(clock, drawn, [from, Object.fromEntries(to)], arrival);
    }
  }, []);
}

/** Lets a finger hold what moves. */
interface Holding {
  /** Draws it at `look`, stopping any motion. */
  at(look: string): void;
  /** Lets it go, to move from there into its own look. */
  letGo(): void;
}

/**
 * Moves `moving` of `element` into its new look each time `changes` change, from however it is drawn just then, even held;
 * at once where `timed` is null. `there` is called when it arrives, but not if it is sent elsewhere on the way.
 */
export function useChanged(
  element: RefObject<HTMLElement | null>,
  moving: Moving,
  timed: Timed | null,
  changes: readonly unknown[],
  there: () => void = () => undefined,
): Holding {
  const clock = useClock();
  const motion = useRef<Animation | null>(null);
  const isHeld = useRef(false);
  const goes = (from: string | null) => {
    const drawn = element.current;
    if (drawn === null || from === null) {
      return;
    }
    motion.current?.cancel();
    if (isHeld.current) {
      isHeld.current = false;
      drawn.style[moving] = "";
    }
    const to = lookOf(drawn, moving);
    if (timed === null || from === to) {
      there();
      return;
    }
    motion.current = animated(clock, drawn, [{ [moving]: from }, { [moving]: to }], timed);
    // A cancelled motion rejects.
    void motion.current.finished.then(there, () => undefined);
  };
  // Read before the page is drawn anew, so this is how it looks now, even halfway through a motion.
  const before = element.current === null ? null : lookOf(element.current, moving);
  useLayoutEffect(() => goes(before), changes);
  // The page itself outlives the part that moves it, and must be left at its own look.
  useLayoutEffect(() => () => motion.current?.cancel(), []);
  return {
    at: (look) => {
      motion.current?.cancel();
      if (element.current !== null) {
        isHeld.current = true;
        element.current.style[moving] = look;
      }
    },
    letGo: () => goes(element.current === null ? null : lookOf(element.current, moving)),
  };
}

/**
 * A part, and the line of it that says where it stands: its top or bottom on the screen, or one so many CSS pixels down
 * from anything that holds still. For a part inside another that is sent too, that is from the outer one's line. What it
 * `cuts` off, inside it, stays where it is as the part moves over it.
 */
export type Stands = readonly [part: HTMLElement | null, line: "top" | "bottom" | number, cuts?: HTMLElement | null];

/** Each time the page is drawn anew, moves every part that now `stands` elsewhere from where it stood just before; not
 * at all where `timed` is null. `there` is called once all of them have arrived. */
export function useSent(
  stands: () => readonly Stands[],
  timed: Timed | null,
  there: () => void = () => undefined,
): void {
  const clock = useClock();
  const sent = useRef(new WeakMap<HTMLElement, { readonly by: number; readonly motion: Animation }>());
  const stood = new Map(linesDown(stands()));
  useLayoutEffect(() => {
    const goes = linesDown(stands()).flatMap(([part, down]) => {
      const was = stood.get(part);
      if (was === undefined || was === down || timed === null) {
        return [];
      }
      // What was left of its last way, if it hadn't arrived.
      const last = sent.current.get(part);
      const left = last === undefined ? 0 : last.by * (1 - (last.motion.effect?.getComputedTiming().progress ?? 1));
      last?.motion.cancel();
      const by = was - down + left;
      const rests = new DOMMatrix(lookOf(part, "transform")).m42;
      const at = (y: number): Keyframe => ({ transform: `translateY(${y}px)` });
      const motion = animated(clock, part, [at(rests + by), at(rests)], timed);
      sent.current.set(part, { by, motion });
      return [motion.finished];
    });
    if (goes.length > 0) {
      void Promise.all(goes).then(there, () => undefined);
    }
  });
}

// How far down each part that `stands` somewhere is. What a part cuts off goes up as it goes down.
function linesDown(stands: readonly Stands[]): readonly (readonly [part: HTMLElement, down: number])[] {
  return stands.flatMap(([part, line, cuts]) => {
    if (part === null) {
      return [];
    }
    const down = typeof line === "number" ? line : part.getBoundingClientRect()[line];
    return cuts ? [[part, down] as const, [cuts, -down] as const] : [[part, down] as const];
  });
}

/** What is drawn for `now`: `now` itself, or, once that is null, what it last was, until the function given with it says
 * it is gone. For what must stay drawn while it leaves. */
export function useKeptUntilGone<Shown>(now: Shown | null): readonly [kept: Shown | null, gone: () => void] {
  const kept = useRef(now);
  const [, redraw] = useState(0);
  if (now !== null) {
    kept.current = now;
  }
  const gone = () => {
    kept.current = null;
    redraw((count) => count + 1);
  };
  return [kept.current, gone];
}

/** Dims `element` to the opacity `to` and brings it back, over and over while it is `going`, each time as `timed` says.
 * Stopped, it holds still where it is. */
export function usePulsing(element: RefObject<HTMLElement | null>, to: string, timed: Timed, going: boolean): void {
  const clock = useClock();
  useLayoutEffect(() => {
    if (element.current === null || !going) {
      return;
    }
    const pulse = [{ opacity: 1 }, { opacity: to }, { opacity: 1 }];
    const motion = animate(element.current, pulse, timed, Number.POSITIVE_INFINITY);
    const stop = clock.drives(motion, "for good");
    return () => {
      stop();
      motion.pause();
    };
  }, [going]);
}

const lookOf = (element: HTMLElement, moving: Moving): string => getComputedStyle(element)[moving];

// Moves `element` through `keyframes` once, in `clock`'s time.
function animated(clock: Clock, element: HTMLElement, keyframes: Keyframe[], timed: Timed): Animation {
  const motion = animate(element, keyframes, timed, 1);
  const stop = clock.drives(motion, timed.forGood ? "for good" : "ends");
  void motion.finished.then(stop, stop);
  return motion;
}

function animate(element: HTMLElement, keyframes: Keyframe[], timed: Timed, iterations: number): Animation {
  return element.animate(keyframes, {
    duration: motionTime(timed.lasts) * MS_PER_SECOND,
    delay: timed.waits === undefined ? 0 : motionTime(timed.waits) * MS_PER_SECOND,
    // While it waits, it shows how it starts.
    fill: "backwards",
    easing: getComputedStyle(element).getPropertyValue(`--ease-${timed.eases}`).trim(),
    iterations,
  });
}
