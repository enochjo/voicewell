import type { Timed } from "../look/hooks/looks";
import { timed, timedAfter } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { bubbleOf, isMarkedAs, partIn, partsIn, rowAround, rowsOf, type SlidingPart } from "./session_parts";

export const GLIDES = timed("--motion-glide", "--ease-gliding");
const CLOSES_THE_GAP = timedAfter({ waits: "--motion-gap-waits", lasts: "--motion-glide" }, "--ease-gliding");
const UNROLLS = timed("--motion-unroll", "--ease-unrolling");

const SLIDING: readonly SlidingPart[] = ["speaker", "said", "not captioned", "foot"];

interface Off {
  readonly across: number;
  readonly down: number;
}

interface Cut {
  readonly top: number;
  readonly bottom: number;
  readonly far: number;
}

interface Late extends Cut {
  readonly down: number;
  readonly parts: ReadonlyMap<HTMLElement, Off>;
}

interface Glide {
  readonly late: Late;
  readonly motions: readonly Animation[];
}

interface Span {
  readonly top: number;
  readonly bottom: number;
}

interface Inside {
  readonly words: number;
  readonly wide: number;
  readonly parts: ReadonlyMap<HTMLElement, Off>;
}

export type Rows = ReadonlyMap<HTMLElement, Span>;

export interface Laid {
  readonly from: number;
  readonly rows: Rows;
  readonly insides: ReadonlyMap<HTMLElement, Inside>;
}

const LEAST_PX = 0.1;
const IN_PLACE: Off = { across: 0, down: 0 };
const NOT_LATE: Late = { down: 0, top: 0, bottom: 0, far: 0, parts: new Map() };

const glides = new WeakMap<HTMLElement, Glide>();
const drawnWith = new Map<HTMLElement, () => void>();
const sliding = new Set<HTMLElement>();
let stopFrames: (() => void) | null = null;

export function rowsIn(session: HTMLElement, from: number): Rows {
  return new Map(
    rowsOf(session).map((row) => {
      const { top, bottom } = row.getBoundingClientRect();
      const { down } = lateNow(row);
      return [row, { top: top - down + from, bottom: bottom - down + from }];
    }),
  );
}

export function laidFrom(from: number, rows: Rows): Laid {
  const high = tokenNumber("--visible-height");
  const near = [...rows].filter(([, { top, bottom }]) => bottom > from - high && top < from + 2 * high);
  return { from, rows, insides: new Map(near.flatMap(([row]) => insideOf(row).map((inside) => [row, inside]))) };
}

export function movedDown(row: HTMLElement, { was, rows }: { readonly was: Laid; readonly rows: Rows }): number {
  const [before, now] = [was.rows.get(row), rows.get(row)];
  const [inside] = insideOf(row);
  return before === undefined || now === undefined
    ? 0
    : now.top - before.top + cameAbove({ was: was.insides.get(row), now: inside });
}

export function foundAgain(laid: Laid, rows: Rows): Laid {
  const now = new Map([...rows.keys()].map((row) => [bubbleOf(row) ?? row, row]));
  const again = <Kept>(were: ReadonlyMap<HTMLElement, Kept>) =>
    new Map([...were].map(([row, kept]) => [now.get(bubbleOf(row) ?? row) ?? row, kept]));
  return { ...laid, rows: again(laid.rows), insides: again(laid.insides) };
}

const cameAbove = ({ was, now }: { readonly was: Inside | undefined; readonly now: Inside | undefined }) =>
  was === undefined || now === undefined ? 0 : now.words - was.words;

function insideOf(row: HTMLElement): readonly Inside[] {
  const bubble = partIn(row, "bubble");
  if (bubble === null) {
    return [];
  }
  const { top, right, width } = bubble.getBoundingClientRect();
  const said = partIn(bubble, "said");
  const words = said === null ? 0 : said.getBoundingClientRect().top - top;
  const late = lateNow(row).parts;
  const parts = partsIn(bubble, SLIDING).map((part) => {
    const is = part.getBoundingClientRect();
    const { across, down } = late.get(part) ?? IN_PLACE;
    const starts = getComputedStyle(part).direction === "rtl" ? "right" : "left";
    return [part, { across: is[starts] - right - across, down: is.top - top - words - down }] as const;
  });
  return [{ words, wide: width, parts: new Map(parts) }];
}

interface Change {
  readonly was: Laid;
  readonly now: Laid;
}

export function glide(change: Change): void {
  const { now } = change;
  const high = tokenNumber("--visible-height");
  const changes: [HTMLElement, Late][] = [];
  let changed = false;
  let edgeAbove = 0;
  for (const [row, span] of now.rows) {
    const still = lateNow(row);
    const late = lateFrom(row, change) ?? { ...NOT_LATE, down: edgeAbove };
    edgeAbove = late.down - late.bottom;
    const top = span.top - now.from + Math.min(0, late.down);
    const bottom = span.bottom - now.from + Math.max(0, late.down);
    if (bottom > -high && top < 2 * high) {
      changes.push([row, late]);
      changed ||= differs(still, late);
    }
  }
  if (!changed) {
    return;
  }
  const timing = timingOf(changes, change);
  for (const [row, late] of changes) {
    plays(row, late, timing);
  }
}

function timingOf(changes: readonly (readonly [HTMLElement, Late])[], { was, now }: Change): Timed {
  if (changes.some(([row, { bottom }]) => bottom !== 0 && isMarkedAs(row, "ending"))) {
    return UNROLLS;
  }
  const isGone = [...was.rows.keys()].some((row) => !now.rows.has(row));
  return isGone && changes.some(([, { down }]) => down < 0) ? CLOSES_THE_GAP : GLIDES;
}

const seen = (px: number) => (Math.abs(px) < LEAST_PX ? 0 : px);

const differs = (one: Late, other: Late) =>
  (["down", "top", "bottom", "far"] as const).some((edge) => seen(one[edge] - other[edge]) !== 0);

function lateFrom(row: HTMLElement, { was, now }: Change): Late | null {
  const [before, is] = [was.rows.get(row), now.rows.get(row)];
  if (before === undefined || is === undefined) {
    return null;
  }
  const [inside, insideNow] = [was.insides.get(row), now.insides.get(row)];
  const still = lateNow(row);
  const moved = now.from - was.from;
  const above = cameAbove({ was: inside, now: insideNow });
  const down = before.top - is.top + moved - above;
  if (inside === undefined || insideNow === undefined) {
    return { ...NOT_LATE, down: seen(still.down + down) };
  }
  const parts = [...insideNow.parts].map(([part, at]) => {
    const [stood, left] = [inside.parts.get(part) ?? at, still.parts.get(part) ?? IN_PLACE];
    const across = seen(stood.across - at.across + left.across);
    return [part, { across, down: seen(stood.down - at.down + left.down) }] as const;
  });
  return {
    down: seen(still.down + down),
    top: seen(still.top + above),
    bottom: seen(still.bottom + down - (before.bottom - is.bottom + moved)),
    far: seen(still.far + insideNow.wide - inside.wide),
    parts: new Map(parts),
  };
}

function plays(row: HTMLElement, late: Late, timing: Timed): void {
  for (const motion of glides.get(row)?.motions ?? []) {
    motion.cancel();
  }
  glides.delete(row);
  const motions = [...moves(row, { across: 0, down: late.down }, timing)];
  const bubble = partIn(row, "bubble");
  const { top, bottom, far } = late;
  const slides = [top, bottom, far].some((edge) => edge !== 0);
  if (bubble !== null && slides) {
    const corners = getComputedStyle(bubble).borderRadius;
    const cut = (edges: Cut) => ({
      clipPath: `inset(${edges.top}px 0px ${edges.bottom}px ${edges.far}px round ${corners})`,
    });
    motions.push(timing.plays(bubble, [cut(late), cut(NOT_LATE)], 1));
  }
  motions.push(...[...late.parts].flatMap(([part, off]) => moves(part, off, timing)));
  for (const motion of motions) {
    motion.startTime = document.timeline.currentTime;
  }
  if (motions.length > 0) {
    glides.set(row, { late, motions });
  }
  if (bubble !== null && slides) {
    drawsWhileItSlides(bubble);
  }
}

function moves(part: HTMLElement, off: Off, timing: Timed): readonly Animation[] {
  const at = ({ across, down }: Off): Keyframe => ({
    transform: `translate(${across}px, ${down}px)`,
    composite: "add",
  });
  return off.across === 0 && off.down === 0 ? [] : [timing.plays(part, [at(off), at(IN_PLACE)], 1)];
}

function lateNow(row: HTMLElement): Late {
  const now = glides.get(row);
  const left = 1 - (now?.motions[0]?.effect?.getComputedTiming().progress ?? 1);
  if (now === undefined || left === 0) {
    return NOT_LATE;
  }
  const { down, top, bottom, far, parts } = now.late;
  return {
    down: down * left,
    top: top * left,
    bottom: bottom * left,
    far: far * left,
    parts: new Map([...parts].map(([part, off]) => [part, { across: off.across * left, down: off.down * left }])),
  };
}

export const lateEdges = (bubble: HTMLElement): Cut => lateNow(rowAround(bubble));

export function whenItSlides(bubble: HTMLElement, slid: () => void): () => void {
  drawnWith.set(bubble, slid);
  return () => drawnWith.delete(bubble);
}

function drawsWhileItSlides(bubble: HTMLElement): void {
  sliding.add(bubble);
  drawnWith.get(bubble)?.();
  stopFrames ??= clock.frames(() => {
    for (const one of sliding) {
      drawnWith.get(one)?.();
      if (!one.isConnected || lateNow(rowAround(one)) === NOT_LATE) {
        sliding.delete(one);
      }
    }
    if (sliding.size === 0) {
      stopFrames?.();
      stopFrames = null;
    }
  });
}
