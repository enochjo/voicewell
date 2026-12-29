import { motionTime, tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { whenItsEndMoves } from "../world/visible_height";
import { hear, scrollDown, scrolledTo } from "../world/world";
import type { Following } from "./hooks/following";
import { partIn } from "./session_parts";

const NEAR_THE_END = 60;
const LEFT_TO_THE_READER = 0.2;
const LONGEST_FRAME = 0.1;

export function closeUp(session: HTMLElement): void {
  const past = -toItsEnd(session);
  if (past >= 1) {
    scrollDown(-past);
  }
}

export function followingOf(session: HTMLElement, conversing: boolean, held: () => boolean): Following {
  const conversation = conversing ? partIn(session, "conversation") : null;
  scrollDown(toItsEnd(session));
  const problems = problemsUnder(conversation, session);
  let following = true;
  let gliding = false;
  let glidesFrom = scrolledTo();
  let stopFrames: (() => void) | null = null;
  let last = 0;

  const nearItsEnd = () => toItsEnd(session) < NEAR_THE_END;
  const look = ({ readerScrolls }: { readonly readerScrolls: boolean }) => {
    if (held()) {
      return;
    }
    if (nearItsEnd()) {
      following = true;
    } else if (readerScrolls) {
      following = false;
    }
  };
  const reader = readersHold((scrolledUp) => {
    gliding &&= !scrolledUp;
    look({ readerScrolls: scrolledUp });
  });
  const scrolled = () => {
    if (reader.holds() || (scrolledTo() < glidesFrom && !nearItsEnd())) {
      reader.touched();
    }
    look({ readerScrolls: !gliding });
  };
  const endMoved = () => {
    look({ readerScrolls: false });
    problems.pushedDown();
    if (!gliding) {
      glidesFrom = scrolledTo();
    }
    gliding = following && !held();
    if ((gliding || problems.lifted() > 0) && stopFrames === null) {
      last = clock.now();
      stopFrames = clock.frames(framed);
    }
  };
  const framed = (now: number) => {
    const gap = toItsEnd(session);
    gliding &&= Math.abs(gap) >= 1;
    if (!gliding && problems.lifted() === 0) {
      stopFrames?.();
      stopFrames = null;
      return;
    }
    const settles = motionTime("--motion-glide");
    const share = settles === 0 ? 1 : 1 - Math.exp(-Math.min(now - last, LONGEST_FRAME) / settles);
    const closed = (left: number) => Math.min(left, Math.max(1, left * share));
    last = now;
    if (gliding && !reader.holds()) {
      scrollDown(Math.sign(gap) * closed(Math.abs(gap)));
    }
    problems.liftTo(problems.lifted() - closed(problems.lifted()));
  };

  const stopHearing = whenItsEndMoves(conversation === null ? [session] : [session, conversation], endMoved);
  const unheard = new AbortController();
  hear("scroll", scrolled, { passive: true, signal: unheard.signal });
  return {
    endMoved,
    toTheEnd: () => {
      look({ readerScrolls: false });
      if (following && !(reader.holds() || held())) {
        scrollDown(toItsEnd(session));
      }
    },
    stop: () => {
      stopFrames?.();
      reader.stop();
      problems.liftTo(0);
      stopHearing();
      unheard.abort();
    },
  };
}

interface ReadersHold {
  readonly holds: () => boolean;
  readonly touched: () => void;
  readonly stop: () => void;
}

function readersHold(letGo: (scrolledUp: boolean) => void): ReadersHold {
  let caught: { readonly at: number; readonly stopWaiting: () => void } | null = null;
  const touched = () => {
    const at = caught?.at ?? scrolledTo();
    caught?.stopWaiting();
    const stopWaiting = clock.after(LEFT_TO_THE_READER, () => {
      caught = null;
      letGo(at - scrolledTo() >= 1);
    });
    caught = { at, stopWaiting };
  };
  const unheard = new AbortController();
  for (const touch of ["touchstart", "touchmove", "wheel"] as const) {
    hear(touch, touched, { passive: true, signal: unheard.signal });
  }
  return {
    holds: () => caught !== null,
    touched,
    stop: () => {
      caught?.stopWaiting();
      unheard.abort();
    },
  };
}

function problemsUnder(conversation: HTMLElement | null, session: HTMLElement) {
  let stoodHigh = conversation?.offsetHeight ?? 0;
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
    pushedDown: () => {
      const high = conversation?.offsetHeight ?? 0;
      liftTo(Math.max(0, lifted + high - stoodHigh));
      stoodHigh = high;
    },
  };
}

function toItsEnd(session: HTMLElement): number {
  const { top, bottom } = session.getBoundingClientRect();
  const hidden = bottom - tokenNumber("--visible-height");
  return hidden > 0 ? hidden : Math.min(0, Math.max(hidden, top));
}
