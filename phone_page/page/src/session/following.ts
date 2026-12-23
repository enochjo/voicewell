// The page kept to a session's end. It glides down to the newest words as they come, unless its reader scrolled up. What
// Voicewell says is wrong stays last under them, and still on the screen as words push it down.
import { type RefObject, useLayoutEffect, useRef } from "react";
import { FOLDS, useSent } from "../look/motion";
import { motionTime, tokenNumber } from "../look/token_values";
import type { Clock } from "../world/clock";
import { useClock } from "../world/page_given";
import { whenItsEndMoves } from "../world/visible_height";
import { partIn, standingIn } from "./session_parts";

// How near the end, in CSS pixels, a reader counts as reading the newest words; guessed.
const NEAR_THE_END = 60;
// How long, in seconds, the glide waits after the reader last touched or moved the page, so it never pulls against a
// finger or Safari's momentum; guessed.
const LEFT_TO_THE_READER = 0.2;
// The most one frame of the glide counts for, in seconds, so a page back from the background doesn't leap; guessed.
const LONGEST_FRAME = 0.1;

/** Shows the end of `session` when drawn, and again as `conversing` changes. Then glides after it, unless `held` or its
 * reader scrolled up. The function returned takes a reader still followed there at once. */
export function useFollowing(session: RefObject<HTMLElement | null>, conversing: boolean, held: boolean): () => void {
  const clock = useClock();
  const isHeld = useRef(held);
  const following = useRef<Following | null>(null);
  useLayoutEffect(() => {
    if (session.current === null) {
      return;
    }
    following.current = followingOf(session.current, clock, () => isHeld.current);
    return following.current.stop;
  }, [clock, session, conversing]);
  useLayoutEffect(() => {
    if (isHeld.current !== held) {
      isHeld.current = held;
      following.current?.endMoved();
    }
  }, [held]);
  return () => following.current?.toTheEnd();
}

/** Closes up what stands around something each time the page is drawn with it `gone` from `session`, never leaving the
 * page past the session's end. */
export function useClosedUp(session: RefObject<HTMLElement | null>, gone: boolean): void {
  useLayoutEffect(() => {
    const past = gone && session.current !== null ? -toItsEnd(session.current) : 0;
    // Asked to scroll by less than a pixel just as it pulls back a page grown shorter, WebKit was seen to pull it back twice.
    if (past >= 1) {
      window.scrollBy(0, -past);
    }
  });
  useSent(() => standingIn(session.current), gone ? FOLDS : null);
}

interface Following {
  // The end may have moved, or the page been held or let go.
  readonly endMoved: () => void;
  readonly toTheEnd: () => void;
  readonly stop: () => void;
}

// Shows the end of `session`, then follows it until stopped.
function followingOf(session: HTMLElement, clock: Clock, held: () => boolean): Following {
  window.scrollBy(0, toItsEnd(session));
  const conversation = partIn(session, "conversation");
  const reader = readerOf(session, clock);
  const problems = problemsUnder(conversation, session);
  // Whether the reader is at the newest words, and whether the page is now on its way to them.
  let following = true;
  let gliding = false;
  let stopFrames: (() => void) | null = null;
  let last = 0;

  // Takes in how the reader moved the page since it was last looked at.
  const look = () => {
    // Under what is open over it the reader can't move it, though Safari may, for the keyboard.
    if (held()) {
      gliding = false;
      reader.moveIsOurs();
      return;
    }
    const scrolledUp = reader.moved() < 0;
    if (toItsEnd(session) < NEAR_THE_END) {
      following = true;
    } else if (scrolledUp) {
      following = false;
    }
    // Scrolled up even a little, the page stays put until its end next moves.
    if (scrolledUp) {
      gliding = false;
    }
  };
  const endMoved = () => {
    look();
    problems.pushedDown();
    gliding = following && !held();
    if ((gliding || problems.lifted() > 0) && stopFrames === null) {
      last = clock.now();
      stopFrames = clock.frames(framed);
    }
  };
  const framed = (now: number) => {
    look();
    const gap = toItsEnd(session);
    if (Math.abs(gap) < 1 || !following) {
      gliding = false;
    }
    if (!gliding && problems.lifted() === 0) {
      stopFrames?.();
      stopFrames = null;
      return;
    }
    // Each frame closes the same share of what is left, so it glides fast and slows into place; Reduce motion jumps.
    const settles = motionTime("--motion-glide");
    const share = settles === 0 ? 1 : 1 - Math.exp(-Math.min(now - last, LONGEST_FRAME) / settles);
    const closed = (left: number) => Math.min(left, Math.max(1, left * share));
    last = now;
    if (gliding && now - reader.lastTouched() >= LEFT_TO_THE_READER) {
      window.scrollBy(0, Math.sign(gap) * closed(Math.abs(gap)));
    }
    // Both close alike, so what is wrong stands still on the screen as the page follows.
    problems.liftTo(problems.lifted() - closed(problems.lifted()));
    reader.moveIsOurs();
  };

  const stopHearing = whenItsEndMoves(conversation === null ? [session] : [session, conversation], endMoved);
  window.addEventListener("scroll", look, { passive: true });
  return {
    endMoved,
    toTheEnd: () => {
      look();
      if (following && !held()) {
        gliding = false;
        window.scrollBy(0, toItsEnd(session));
        reader.moveIsOurs();
      }
    },
    stop: () => {
      stopFrames?.();
      problems.liftTo(0);
      stopHearing();
      window.removeEventListener("scroll", look);
      reader.leave();
    },
  };
}

// Tells the reader's own moves of the page from ours and the browser's.
function readerOf(session: HTMLElement, clock: Clock) {
  // How tall the session and what shows of the page are, as one value to compare.
  const sizesNow = () => `${session.offsetHeight} in ${tokenNumber("--visible-height")}`;
  let stood = window.scrollY;
  let sizes = sizesNow();
  let lastTouched = Number.NEGATIVE_INFINITY;
  const touched = () => {
    lastTouched = clock.now();
  };
  const moveIsOurs = () => {
    stood = window.scrollY;
    sizes = sizesNow();
  };
  const heard = new AbortController();
  for (const touch of ["touchstart", "touchmove", "wheel"]) {
    window.addEventListener(touch, touched, { passive: true, signal: heard.signal });
  }
  return {
    // How far down, in CSS pixels, the reader moved the page since the last call here or to moveIsOurs.
    moved: () => {
      const by = window.scrollY - stood;
      // As sizes change, the browser itself moves a page left past its end back to it.
      if (sizesNow() !== sizes) {
        moveIsOurs();
        return 0;
      }
      // A slow finger moves it less than a pixel a frame, so its moves add up until they count.
      if (Math.abs(by) < 1) {
        return 0;
      }
      moveIsOurs();
      touched();
      return by;
    },
    // The page stands where it now does by no move of the reader's.
    moveIsOurs,
    lastTouched: () => lastTouched,
    leave: () => heard.abort(),
  };
}

// What Voicewell says is wrong, under `conversation` in `session`, drawn for a while above its new place as words push it down.
function problemsUnder(conversation: HTMLElement | null, session: HTMLElement) {
  let stoodHigh = conversation?.offsetHeight ?? 0;
  // How far above its place it is drawn, in CSS pixels.
  let lifted = 0;
  const liftTo = (by: number) => {
    const problems = partIn(session, "problems");
    lifted = problems === null ? 0 : by;
    if (problems !== null) {
      problems.style.transform = lifted === 0 ? "" : `translateY(${-lifted}px)`;
    }
  };
  return {
    lifted: () => lifted,
    liftTo,
    // Lifts it by as much as the conversation has grown, so it is drawn where it was.
    pushedDown: () => {
      const high = conversation?.offsetHeight ?? 0;
      liftTo(Math.max(0, lifted + high - stoodHigh));
      stoodHigh = high;
    },
  };
}

// How far down, in CSS pixels, to scroll the page for the end of `session` to show. Below 0 where it is scrolled past that
// end, or, where the whole session fits, past its start.
function toItsEnd(session: HTMLElement): number {
  const { top, bottom } = session.getBoundingClientRect();
  const hidden = bottom - tokenNumber("--visible-height");
  return hidden > 0 ? hidden : Math.min(0, Math.max(hidden, top));
}
