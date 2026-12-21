// The Scripted World's clock: it stands still until it is stepped, and everything waiting on it, and every motion
// drawn, moves only then, so the same steps always draw the same page.
import type { Clock } from "./clock";
import { MS_PER_SECOND } from "./token_values";

/** A clock that moves only when stepped. */
export interface SteppedClock extends Clock {
  /** Moves the clock on by `seconds`: each wait due ends in turn, then each frame is drawn at the new time. */
  step(seconds: number): void;
  /** Whether anything that ends is still moving. */
  moving(): boolean;
}

// A wait for the clock to reach `at`, in the order the waits were made.
interface Waiting {
  readonly at: number;
  readonly made: number;
  readonly then: () => void;
}

/** A stepped clock standing at 0. */
export function steppedClock(): SteppedClock {
  let now = 0;
  let made = 0;
  let waits: Waiting[] = [];
  const drawing = new Set<(now: number) => void>();
  const drawingForGood = new Set<(now: number) => void>();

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
    const stop = drawnBy(lasts === "ends" ? drawing : drawingForGood)((at) => {
      if (ended) {
        stop();
        animation.finish();
      } else {
        const through = (at - start) * MS_PER_SECOND;
        ended = through >= end;
        animation.currentTime = Math.min(through, end);
      }
    });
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
      for (let due = waits[0]; due !== undefined && due.at <= to; due = waits[0]) {
        waits = waits.slice(1);
        now = due.at;
        due.then();
      }
      now = to;
      for (const then of [...drawing, ...drawingForGood]) {
        then(now);
      }
    },
    moving: () => drawing.size > 0,
  };
}
