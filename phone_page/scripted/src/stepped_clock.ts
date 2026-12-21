// The Scripted World's clock: it stands still until it is stepped, and everything waiting on it, and every motion
// drawn, moves only then, so the same steps always draw the same page.
import type { Clock } from "../../page/src/clock";
import { MS_PER_SECOND } from "../../page/src/token_values";

/** A clock that moves only when stepped. */
export interface SteppedClock extends Clock {
  /**
   * Moves the clock on by `seconds`: each wait due ends in turn, then each frame is drawn at the new time. Gives whether
   * it only moved animations of transform and opacity, none to its end, so no frame need answer it.
   */
  step(seconds: number): boolean;
  /** Whether anything that ends is still moving. */
  moving(): boolean;
}

// A wait for the clock to reach `at`, in the order the waits were made.
interface Waiting {
  readonly at: number;
  readonly made: number;
  readonly then: () => void;
}

// What a keyframe of an animation that changes no size or scroll may hold: transform and opacity, and where it falls
// and how it eases.
const NO_SIZE_OR_SCROLL = new Set(["transform", "opacity", "offset", "computedOffset", "easing", "composite"]);

/** A stepped clock standing at 0. */
export function steppedClock(): SteppedClock {
  let now = 0;
  let made = 0;
  let waits: Waiting[] = [];
  const drawing = new Set<(now: number) => void>();
  const drawingForGood = new Set<(now: number) => void>();
  // What is drawn only by moving an animation of transform and opacity on; and whether one finished this step.
  const movingOnlyLooks = new Set<(now: number) => void>();
  let finished = false;

  const wait = (at: number, then: () => void) => {
    const one = { at, made: made++, then };
    waits = [...waits, one].sort((a, b) => a.at - b.at || a.made - b.made);
    return () => {
      waits = waits.filter((each) => each !== one);
    };
  };
  const after = (seconds: number, then: () => void) => wait(now + seconds, then);
  const every = (seconds: number, then: () => void) => {
    let stop = after(seconds, function again() {
      stop = after(seconds, again);
      then();
    });
    return () => stop();
  };
  const drawnBy = (each: Set<(now: number) => void>) => (then: (now: number) => void) => {
    each.add(then);
    return () => {
      each.delete(then);
    };
  };

  // Holds `animation` still at its start, then sets it to the clock's time as each frame is drawn; its last frame is
  // drawn at its very end before it finishes, so what it ends on is seen.
  const drives = (animation: Animation, lasts: "ends" | "for good") => {
    animation.pause();
    animation.currentTime = 0;
    const start = now;
    const end = Number(animation.effect?.getComputedTiming().endTime ?? 0);
    let ended = false;
    const drawn = (at: number) => {
      if (ended) {
        finished = true;
        stop();
        animation.finish();
      } else {
        const through = (at - start) * MS_PER_SECOND;
        ended = through >= end;
        animation.currentTime = Math.min(through, end);
      }
    };
    const looks = (animation.effect as KeyframeEffect | null)?.getKeyframes() ?? [];
    if (looks.every((look) => Object.keys(look).every((property) => NO_SIZE_OR_SCROLL.has(property)))) {
      movingOnlyLooks.add(drawn);
    }
    const stopDrawing = drawnBy(lasts === "ends" ? drawing : drawingForGood)(drawn);
    const stop = () => {
      stopDrawing();
      movingOnlyLooks.delete(drawn);
    };
    return stop;
  };

  return {
    now: () => now,
    after,
    every,
    frames: drawnBy(drawing),
    drives,
    step: (seconds) => {
      const to = now + seconds;
      const waited = (waits[0]?.at ?? Number.POSITIVE_INFINITY) <= to;
      finished = false;
      for (let due = waits[0]; due !== undefined && due.at <= to; due = waits[0]) {
        waits = waits.slice(1);
        now = due.at;
        due.then();
      }
      now = to;
      const drawn = [...drawing, ...drawingForGood];
      for (const then of drawn) {
        then(now);
      }
      return !waited && !finished && drawn.every((then) => movingOnlyLooks.has(then));
    },
    moving: () => drawing.size > 0,
  };
}
