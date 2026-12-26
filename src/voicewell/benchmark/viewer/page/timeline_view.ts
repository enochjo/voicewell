import { useRef } from "react";
import type { Span } from "./clip_shown";

export const TIMELINE_LABELS = 112;
export const Z_ORDER = { block: 1, driftFlag: 2, selectedBlock: 3, now: 4, labels: 5 };
const DRAWN_PAST_EDGE = 20;

export interface Zoom {
  readonly pxPerSecond: number;
  readonly secondsPerMark: number;
}

export const FIRST_ZOOM: Zoom = { pxPerSecond: 34, secondsPerMark: 2 };
const ZOOMS: readonly Zoom[] = [
  { pxPerSecond: 12, secondsPerMark: 10 },
  { pxPerSecond: 20, secondsPerMark: 5 },
  FIRST_ZOOM,
  { pxPerSecond: 55, secondsPerMark: 2 },
  { pxPerSecond: 90, secondsPerMark: 1 },
  { pxPerSecond: 150, secondsPerMark: 1 },
  { pxPerSecond: 240, secondsPerMark: 1 },
];

export function zoomedOut(from: Zoom): Zoom {
  return ZOOMS.findLast(({ pxPerSecond }) => pxPerSecond < from.pxPerSecond) ?? from;
}

export function zoomedIn(from: Zoom): Zoom {
  return ZOOMS.find(({ pxPerSecond }) => pxPerSecond > from.pxPerSecond) ?? from;
}

export interface TimelineFrame {
  readonly x: (at: number) => number;
  readonly widthOf: (span: Span) => number;
  readonly across: number;
  readonly marks: readonly number[];
  readonly seen: (span: Span) => boolean;
}

export function timelineFrame({
  view,
  width,
  zoom: { pxPerSecond, secondsPerMark },
}: {
  readonly view: number;
  readonly width: number;
  readonly zoom: Zoom;
}): TimelineFrame {
  const middle = TIMELINE_LABELS + (width - TIMELINE_LABELS) / 2;
  const x = (at: number) => middle + (at - view) * pxPerSecond;
  const widthOf = ({ from, to }: Span) => (to - from) * pxPerSecond;
  const across = (width - TIMELINE_LABELS) / pxPerSecond;
  const marks: number[] = [];
  const firstMark = Math.max(0, Math.floor((view - across / 2) / secondsPerMark) * secondsPerMark);
  for (let mark = firstMark; mark < view + across / 2 + secondsPerMark; mark += secondsPerMark) {
    marks.push(mark);
  }
  const seen = ({ from, to }: Span) => x(to) > TIMELINE_LABELS - DRAWN_PAST_EDGE && x(from) < width + DRAWN_PAST_EDGE;
  return { x, widthOf, across, marks, seen };
}

const GLIDE_MS = 200;
const GLIDE_EASING_POWER = 3;

export function useGlide(
  now: number,
  playing: boolean,
  picked: object | null,
): { readonly view: number; readonly dontGlide: () => void } {
  const glide = useRef<{ readonly from: number; readonly startedAt: number } | null>(null);
  const shownAt = useRef(now);
  const last = useRef({ now, picked });
  if (now !== last.current.now) {
    const glides = picked !== last.current.picked && !playing;
    glide.current = glides ? { from: shownAt.current, startedAt: performance.now() } : null;
    last.current = { now, picked };
  }
  shownAt.current = now;
  if (glide.current !== null) {
    const { from, startedAt } = glide.current;
    const share = Math.min(1, Math.max(0, (performance.now() - startedAt) / GLIDE_MS));
    shownAt.current = from + (now - from) * (1 - (1 - share) ** GLIDE_EASING_POWER);
    if (share >= 1) {
      glide.current = null;
    }
  }
  return {
    view: shownAt.current,
    dontGlide: () => {
      last.current = { ...last.current, picked };
    },
  };
}
