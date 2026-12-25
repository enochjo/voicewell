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
  const reader = readerOf(session, held);
  reader.takenOn(toItsEnd(session));
  const problems = problemsUnder(conversation, session);
  let following = true;
  let gliding = false;
  let stopFrames: (() => void) | null = null;
  let last = 0;

  const look = () => {
    const scrolledUp = reader.moved() < 0;
    if (held()) {
      gliding = false;
      return;
    }
    if (toItsEnd(session) < NEAR_THE_END) {
      following = true;
    } else if (scrolledUp) {
      following = false;
    }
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
    const settles = motionTime("--motion-glide");
    const share = settles === 0 ? 1 : 1 - Math.exp(-Math.min(now - last, LONGEST_FRAME) / settles);
    const closed = (left: number) => Math.min(left, Math.max(1, left * share));
    last = now;
    if (gliding && now - reader.lastTouched() >= LEFT_TO_THE_READER) {
      reader.takenOn(Math.sign(gap) * closed(Math.abs(gap)));
    }
    problems.liftTo(problems.lifted() - closed(problems.lifted()));
  };

  const stopHearing = whenItsEndMoves(conversation === null ? [session] : [session, conversation], endMoved);
  const unheard = new AbortController();
  hear("scroll", look, { passive: true, signal: unheard.signal });
  return {
    endMoved,
    toTheEnd: () => {
      look();
      if (following && !held()) {
        gliding = false;
        reader.takenOn(toItsEnd(session));
      }
    },
    stop: () => {
      stopFrames?.();
      problems.liftTo(0);
      stopHearing();
      unheard.abort();
      reader.leave();
    },
  };
}

function readerOf(session: HTMLElement, held: () => boolean) {
  const sizesNow = () => `${session.offsetHeight} in ${tokenNumber("--visible-height")}`;
  let stood = scrolledTo();
  let sizes = sizesNow();
  let lastTouched = Number.NEGATIVE_INFINITY;
  const touched = () => {
    lastTouched = clock.now();
  };
  const standsHere = () => {
    stood = scrolledTo();
    sizes = sizesNow();
  };
  const heard = new AbortController();
  for (const touch of ["touchstart", "touchmove", "wheel"] as const) {
    hear(touch, touched, { passive: true, signal: heard.signal });
  }
  return {
    moved: () => {
      const by = scrolledTo() - stood;
      if (held() || sizesNow() !== sizes) {
        standsHere();
        return 0;
      }
      if (Math.abs(by) < 1) {
        return 0;
      }
      standsHere();
      touched();
      return by;
    },
    takenOn: (by: number) => {
      scrollDown(by);
      standsHere();
    },
    lastTouched: () => lastTouched,
    leave: () => heard.abort(),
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
