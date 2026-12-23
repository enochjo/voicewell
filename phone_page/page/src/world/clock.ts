// The one clock the Phone page reads time from and waits on: the World's.
import { MS_PER_SECOND } from "../look/token_values";

/** @public Time as the page meets it, in seconds. Each function a wait gives stops it, if it hasn't ended. */
export interface Clock {
  /** Where the clock stands: it never goes back. */
  now(): number;
  /** Calls `then` once `seconds` have passed. */
  after(seconds: number, then: () => void): () => void;
  /** Calls `then` every `seconds`. */
  every(seconds: number, then: () => void): () => void;
  /** Calls `then` with where the clock stands each time the page is drawn anew, for what moves by script. */
  frames(then: (now: number) => void): () => void;
  /**
   * Moves `animation`, just set off, in this clock's time, as motion that `lasts` until it ends or for good, which the
   * page stands still around; until the function it gives is called.
   */
  drives(animation: Animation, lasts: "ends" | "for good"): () => void;
}

// Calls `then` with the browser's time each time it draws the page anew.
function eachFrame(then: (now: number) => void): () => void {
  let frame = requestAnimationFrame(function drawn(at) {
    frame = requestAnimationFrame(drawn);
    then(at / MS_PER_SECOND);
  });
  return () => cancelAnimationFrame(frame);
}

/** @public The browser's own clock, as the shipped page runs on. */
export const realClock: Clock = {
  now: () => performance.now() / MS_PER_SECOND,
  after: (seconds, then) => {
    const waiting = setTimeout(then, seconds * MS_PER_SECOND);
    return () => clearTimeout(waiting);
  },
  every: (seconds, then) => {
    const repeating = setInterval(then, seconds * MS_PER_SECOND);
    return () => clearInterval(repeating);
  },
  frames: eachFrame,
  // The browser runs motion in its own time, off the page's thread, as it was set off.
  drives: () => () => undefined,
};
