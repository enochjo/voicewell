// The one clock the Phone page reads time from and waits on, in seconds.
import { MS_PER_SECOND } from "../look/token_values";

/** Time as the page meets it. Each function a wait gives stops it, if it hasn't ended. */
export const clock = {
  /** Where the clock stands: it never goes back. */
  now: (): number => performance.now() / MS_PER_SECOND,
  /** Calls `then` once `seconds` have passed. */
  after(seconds: number, then: () => void): () => void {
    const waiting = setTimeout(then, seconds * MS_PER_SECOND);
    return () => clearTimeout(waiting);
  },
  /** Calls `then` every `seconds`. */
  every(seconds: number, then: () => void): () => void {
    const repeating = setInterval(then, seconds * MS_PER_SECOND);
    return () => clearInterval(repeating);
  },
  /** Calls `then` with where the clock stands each time the page is drawn anew, for what moves by script. */
  frames(then: (now: number) => void): () => void {
    let frame = requestAnimationFrame(function drawn(at) {
      frame = requestAnimationFrame(drawn);
      then(at / MS_PER_SECOND);
    });
    return () => cancelAnimationFrame(frame);
  },
};
