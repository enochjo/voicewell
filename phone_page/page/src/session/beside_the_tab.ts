import { motionTime, tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { whenItsEndMoves, whenMotionIsSwitched, whenResized } from "../world/visible_height";
import { hear } from "../world/world";
import { eased, held } from "./share";

const LONGEST_FRAME = 0.05;
const STILL_FOR_SECONDS = 0.1;
const NEARLY_THERE = 0.001;
const NEARLY_STILL = 0.01;

interface Nearing {
  readonly bubble: Element;
  readonly circleMiddle: () => number;
  readonly draw: (nearness: number) => void;
  onScreen: boolean;
  away: number;
  nearness: number;
  speed: number;
}

interface Tab {
  readonly element: Element;
  readonly screen: IntersectionObserver;
}

const bubbles = new Map<Element, Nearing>();
const leftAt = new WeakMap<Element, { readonly nearness: number; readonly speed: number }>();
let tab: Tab | null = null;
let stopFrames: (() => void) | null = null;
let last = 0;
let movedAt = 0;

export function drawsInTo(element: HTMLElement): () => void {
  const screen = new IntersectionObserver((seen) => {
    for (const { target, isIntersecting } of seen) {
      const one = bubbles.get(target);
      if (one !== undefined) {
        one.onScreen = isIntersecting;
      }
    }
    wake();
  });
  for (const bubble of bubbles.keys()) {
    screen.observe(bubble);
  }
  tab = { element, screen };
  const unheard = new AbortController();
  hear("scroll", wake, { passive: true, signal: unheard.signal });
  const stopHearing = whenItsEndMoves([document.body], wake);
  const stopHearingMotion = whenMotionIsSwitched(wake);
  return () => {
    unheard.abort();
    stopHearing();
    stopHearingMotion();
    screen.disconnect();
    tab = null;
    for (const one of bubbles.values()) {
      one.onScreen = false;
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
  const stands = { bubble, circleMiddle };
  const moving = leftAt.get(bubble) ?? { nearness: nearnessAt(awayFrom(tabsMiddle(), stands)), speed: 0 };
  const one = { ...stands, ...moving, draw, onScreen: false, away: 0 };
  bubbles.set(bubble, one);
  tab?.screen.observe(bubble);
  draw(one.nearness);
  return () => {
    tab?.screen.unobserve(bubble);
    bubbles.delete(bubble);
    leftAt.set(bubble, { nearness: one.nearness, speed: one.speed });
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
  const near = [...bubbles.values()].filter(({ onScreen, nearness }) => onScreen || nearness !== 0);
  const settles = motionTime("--motion-nears");
  const goes = near.map((one) => {
    const away = awayFrom(middle, one);
    const moved = away !== one.away;
    one.away = away;
    return { one, to: nearnessAt(away), moved };
  });
  for (const { one, to, moved } of goes) {
    const isNearing = one.nearness !== to || one.speed !== 0;
    if (isNearing) {
      follow(one, to, { passed, settles });
      one.draw(one.nearness);
    }
    if (isNearing || moved) {
      movedAt = now;
    }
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

const awayFrom = (middle: number | null, { bubble, circleMiddle }: Pick<Nearing, "bubble" | "circleMiddle">) =>
  middle === null ? Number.POSITIVE_INFINITY : Math.abs(bubble.getBoundingClientRect().top + circleMiddle() - middle);

function nearnessAt(away: number): number {
  const reach = tokenNumber("--near-from");
  return eased((reach - away) / (reach - tokenNumber("--near-wholly")));
}

function follow(
  one: Nearing,
  to: number,
  { passed, settles }: { readonly passed: number; readonly settles: number },
): void {
  const off = one.nearness - to;
  const rate = settles === 0 ? 0 : 1 / settles;
  const heading = one.speed + rate * off;
  const left = Math.exp(-rate * passed);
  const nowOff = (off + heading * passed) * left;
  one.speed = (one.speed - rate * heading * passed) * left;
  one.nearness = held(to + nowOff);
  if (settles === 0 || (Math.abs(nowOff) < NEARLY_THERE && Math.abs(one.speed) < NEARLY_STILL)) {
    one.nearness = to;
    one.speed = 0;
  }
}
