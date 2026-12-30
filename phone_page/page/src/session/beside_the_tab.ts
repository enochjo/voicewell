import { motionTime, tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { whenMotionIsSwitched, whenResized, whenVisibleHeightMoves } from "../world/visible_height";
import { hear } from "../world/world";
import { eased, held } from "./share";

const LONGEST_FRAME = 0.05;
const STILL_FOR_SECONDS = 0.1;
const NEARLY_THERE = 0.001;
const NEARLY_STILL = 0.01;

interface CircledBubble {
  readonly bubble: Element;
  readonly circleMiddle: () => number;
}

interface Motion {
  readonly nearness: number;
  readonly speed: number;
}

interface Frame {
  readonly passed: number;
  readonly settles: number;
}

interface Nearing {
  readonly motion: () => Motion;
  readonly seen: (onScreen: boolean) => void;
  readonly mayMove: () => boolean;
  readonly hasMoved: (tabAt: number | null) => boolean;
  readonly hasNeared: (frame: Frame) => boolean;
}

interface Tab {
  readonly element: Element;
  readonly screen: IntersectionObserver;
}

const bubbles = new Map<Element, Nearing>();
const leftAt = new WeakMap<Element, Motion>();
let tab: Tab | null = null;
let stopFrames: (() => void) | null = null;
let last = 0;
let movedAt = 0;

export function drawsInTo(element: HTMLElement): () => void {
  const screen = new IntersectionObserver((seen) => {
    for (const { target, isIntersecting } of seen) {
      bubbles.get(target)?.seen(isIntersecting);
    }
    wake();
  });
  for (const bubble of bubbles.keys()) {
    screen.observe(bubble);
  }
  tab = { element, screen };
  const unheard = new AbortController();
  hear("scroll", wake, { passive: true, signal: unheard.signal });
  const stopHearingSizes = whenResized([document.body], wake);
  const stopHearingHeight = whenVisibleHeightMoves(wake);
  const stopHearingMotion = whenMotionIsSwitched(wake);
  return () => {
    unheard.abort();
    stopHearingSizes();
    stopHearingHeight();
    stopHearingMotion();
    screen.disconnect();
    tab = null;
    for (const one of bubbles.values()) {
      one.seen(false);
    }
    wake();
  };
}

export function movesPastTheTab(conversation: HTMLElement): () => void {
  return whenResized([conversation], () => {
    if (tab !== null) {
      wake();
    }
  });
}

export function whenItNears(bubble: Element, circleMiddle: () => number, draw: (nearness: number) => void): () => void {
  const one = nearing({ bubble, circleMiddle }, draw);
  bubbles.set(bubble, one);
  tab?.screen.observe(bubble);
  draw(one.motion().nearness);
  return () => {
    tab?.screen.unobserve(bubble);
    bubbles.delete(bubble);
    leftAt.set(bubble, one.motion());
  };
}

function nearing(circled: CircledBubble, draw: (nearness: number) => void): Nearing {
  let motion = leftAt.get(circled.bubble) ?? { nearness: nearnessAt(awayFrom(tabsMiddle(), circled)), speed: 0 };
  let onScreen = false;
  let away = 0;
  let to = motion.nearness;
  return {
    motion: () => motion,
    seen: (now) => {
      onScreen = now;
    },
    mayMove: () => onScreen || motion.nearness !== 0,
    hasMoved: (tabAt) => {
      const was = away;
      away = awayFrom(tabAt, circled);
      to = nearnessAt(away);
      return away !== was;
    },
    hasNeared: (frame) => {
      if (motion.nearness === to && motion.speed === 0) {
        return false;
      }
      motion = followed(motion, to, frame);
      draw(motion.nearness);
      return true;
    },
  };
}

function wake(): void {
  if (stopFrames === null) {
    last = clock.now();
    movedAt = last;
    stopFrames = clock.frames(framed);
  }
}

function framed(now: number): void {
  const passed = Math.min(LONGEST_FRAME, Math.max(0, now - last));
  last = now;
  const middle = tabsMiddle();
  const near = [...bubbles.values()].filter((one) => one.mayMove());
  const frame = { passed, settles: motionTime("--motion-nears") };
  const moved = near.map((one) => one.hasMoved(middle));
  const neared = near.map((one) => one.hasNeared(frame));
  if (moved.includes(true) || neared.includes(true)) {
    movedAt = now;
  }
  if (now - movedAt > STILL_FOR_SECONDS) {
    stopFrames?.();
    stopFrames = null;
  }
}

function tabsMiddle(): number | null {
  if (tab === null || tokenNumber("--moves") === 0) {
    return null;
  }
  const { top, height } = tab.element.getBoundingClientRect();
  return top + height / 2;
}

const awayFrom = (middle: number | null, { bubble, circleMiddle }: CircledBubble) =>
  middle === null ? Number.POSITIVE_INFINITY : Math.abs(bubble.getBoundingClientRect().top + circleMiddle() - middle);

function nearnessAt(away: number): number {
  const reach = tokenNumber("--near-from");
  return eased((reach - away) / (reach - tokenNumber("--near-wholly")));
}

function followed(was: Motion, to: number, { passed, settles }: Frame): Motion {
  const off = was.nearness - to;
  const rate = settles === 0 ? 0 : 1 / settles;
  const heading = was.speed + rate * off;
  const left = Math.exp(-rate * passed);
  const nowOff = (off + heading * passed) * left;
  const speed = (was.speed - rate * heading * passed) * left;
  const isThere = settles === 0 || (Math.abs(nowOff) < NEARLY_THERE && Math.abs(speed) < NEARLY_STILL);
  return isThere ? { nearness: to, speed: 0 } : { nearness: held(to + nowOff), speed };
}
