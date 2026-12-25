import { type PointerEvent as Pressed, useRef } from "react";

export const TIMELINE_LABELS = 112;
export const ZOOMS = [12, 20, 34, 55, 90, 150, 240];
export const FIRST_ZOOM = 34;

export function timelineFrame(
  view: number,
  width: number,
  pxPerSecond: number,
): {
  readonly x: (at: number) => number;
  readonly across: number;
  readonly marks: readonly number[];
  readonly seen: (span: { readonly from: number; readonly to: number }) => boolean;
} {
  const middle = TIMELINE_LABELS + (width - TIMELINE_LABELS) / 2;
  const x = (at: number) => middle + (at - view) * pxPerSecond;
  const across = (width - TIMELINE_LABELS) / pxPerSecond;
  const step = secondsPerMark(pxPerSecond);
  const marks: number[] = [];
  for (let mark = Math.max(0, Math.floor((view - across / 2) / step) * step); mark < view + across / 2 + step; ) {
    marks.push(mark);
    mark += step;
  }
  const seen = ({ from, to }: { readonly from: number; readonly to: number }) =>
    x(to) > TIMELINE_LABELS - 20 && x(from) < width + 20;
  return { x, across, marks, seen };
}

function secondsPerMark(pxPerSecond: number): number {
  if (pxPerSecond >= 90) {
    return 1;
  }
  if (pxPerSecond >= 34) {
    return 2;
  }
  return pxPerSecond >= 20 ? 5 : 10;
}

const GLIDE_MS = 200;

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
    shownAt.current = from + (now - from) * (1 - (1 - share) ** 3);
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

const DRAG_PAST = 4;

export function useDrag(begin: () => (moved: number) => void): {
  readonly onPointerDown: (down: Pressed) => void;
  readonly dragged: { readonly current: boolean };
} {
  const dragged = useRef(false);
  const onPointerDown = (down: Pressed) => {
    const drag = begin();
    dragged.current = false;
    const move = (event: PointerEvent) => {
      const moved = event.clientX - down.clientX;
      if (!dragged.current && Math.abs(moved) <= DRAG_PAST) {
        return;
      }
      dragged.current = true;
      drag(moved);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", () => window.removeEventListener("pointermove", move), { once: true });
  };
  return { onPointerDown, dragged };
}
