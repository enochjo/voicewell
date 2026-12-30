import { tokenNumber } from "../look/token_values";
import { lateEdges } from "./gliding";
import type { BubbleAndCircle } from "./hooks/drawn_around";
import { type Edge, type Line, lineFrom, type Melted, type Point, type Slope, walked } from "./shape_line";
import { eased, held } from "./share";

const CLEAR_DOWN = 3;
const CLEAR_ACROSS = 1.25;
const CLEARLY = 0.02;

export interface Sizes {
  readonly top: number;
  readonly right: number;
  readonly wide: number;
  readonly high: number;
  readonly round: number;
  readonly beside: number;
  readonly gap: number;
  readonly circle: number;
  readonly circleGoes: number;
  readonly melts: number;
  readonly meltsEarly: number;
  readonly swellsBy: number;
  readonly swellsAlong: number;
  readonly continues: boolean;
  readonly within: number;
}

export function sizesOf(lines: Element, { bubble, circlePlace, continues }: BubbleAndCircle, within: number): Sizes {
  const both = lines.getBoundingClientRect();
  const { right, width, height } = bubble.getBoundingClientRect();
  const late = lateEdges(bubble);
  const [wide, high] = [width - late.far, height - late.top - late.bottom];
  const across = circlePlace.getBoundingClientRect().width;
  const circle = across / 2;
  const { borderTopLeftRadius, borderTopRightRadius } = getComputedStyle(bubble);
  const cornerOf = (radius: string) => Math.min(Number.parseFloat(radius), wide / 2, high / 2);
  return {
    top: late.top,
    right: right - both.left,
    wide,
    high,
    round: cornerOf(borderTopLeftRadius),
    beside: cornerOf(borderTopRightRadius),
    gap: both.right - across - right,
    circle,
    circleGoes: tokenNumber("--circle-goes"),
    melts: across * tokenNumber("--melts"),
    meltsEarly: tokenNumber("--melts-early"),
    swellsBy: tokenNumber("--swells-by"),
    swellsAlong: circle * tokenNumber("--swells-along"),
    continues,
    within,
  };
}

export interface Outline extends Edge {
  readonly own: number;
  readonly joined: number;
}

export interface Edges {
  readonly bubble: Outline;
  readonly circle: Outline | null;
}

export function edgesOf(sizes: Sizes, nearness: number): Edges {
  if (sizes.continues) {
    return { bubble: restingBubble(sizes, sizes.round), circle: null };
  }
  if (nearness === 0) {
    const besideCircle = Math.min(sizes.circle, sizes.high - sizes.round);
    return { bubble: restingBubble(sizes, besideCircle), circle: restingCircle(sizes) };
  }
  return meltedEdges(sizes, nearness);
}

const alone = (edge: Edge): Outline => ({ ...edge, own: edge.long, joined: 0 });

function restingBubble(sizes: Sizes, starts: number): Outline {
  const { right, beside, within } = sizes;
  const line = lineFrom({ x: right - within, y: starts });
  aroundTheFarSide(line, sizes);
  line.to({ x: right - beside, y: within });
  line.turn(beside - within, { x: right - within, y: beside });
  return alone(line.closed());
}

function restingCircle({ right, gap, circle, within }: Sizes): Outline {
  const [middle, r] = [right + gap + circle, circle - within];
  const line = lineFrom({ x: middle - r, y: circle });
  line.turn(r, { x: middle, y: within });
  line.turn(r, { x: middle + r, y: circle });
  line.turn(r, { x: middle, y: circle + r });
  line.turn(r, { x: middle - r, y: circle });
  return alone(line.closed());
}

function meltedEdges(sizes: Sizes, nearness: number): Edges {
  const { right, wide, high, round, circle, within } = sizes;
  const melting = meltingAt(sizes, nearness);
  const past = melting.meets - within;
  const melted = {
    outside: melting.outside,
    within: past > 0 ? Math.min(within, melting.meets - CLEARLY) : Math.max(within, melting.meets + CLEARLY),
  };
  const farLeft = right - wide + round;
  const footEnds = Math.max(farLeft, right - Math.max(round, circle * CLEAR_ACROSS));
  const isClear = ({ x, y }: Point) =>
    (y >= circle * CLEAR_DOWN && y <= high - round) || (y > high / 2 && x <= footEnds);
  const starts = { x: Math.max(farLeft, right - circle), y: within };
  const side = [starts, ...walked(melted, starts, isClear)];
  const isJoined = side.some((at) => melting.besideCircle(at) > 0);
  const lowerNeck = crossed(side, isJoined ? melting.besideCircle : melting.beforeNearest);
  const line = lineFrom(lowerNeck.at);
  for (const point of side.slice(lowerNeck.next)) {
    line.to(point);
  }
  aroundTheFarSide(line, sizes);
  if (!isJoined) {
    for (const point of side.slice(0, lowerNeck.next)) {
      line.to(point);
    }
    return { bubble: alone(line.closed()), circle: meltedCircle(melted, melting, circle) };
  }
  const upperNeck = crossed(side, (at) => -melting.besideCircle(at));
  for (const point of [...side.slice(0, upperNeck.next), upperNeck.at]) {
    line.to(point);
  }
  const own = line.long();
  for (const point of side.slice(upperNeck.next, lowerNeck.next)) {
    line.to(point);
  }
  const whole = meltingAt(sizes, 1).meets - within;
  return { bubble: { ...line.closed(), own, joined: held(past / whole) }, circle: null };
}

function meltedCircle(melted: Melted, { middle, faces, beforeNearest }: Melting, r: number): Outline {
  const starts = { x: middle + r - melted.within, y: r };
  let above = false;
  const around = walked(melted, starts, ({ x, y }) => {
    above ||= x < middle && y < r;
    return above && x > middle && y >= r;
  });
  const tip = crossed(around, (at) => (faces(at) ? -beforeNearest(at) : r));
  const line = lineFrom(tip.at);
  for (const point of [...around.slice(tip.next, -1), starts, ...around.slice(0, tip.next)]) {
    line.to(point);
  }
  return alone(line.closed());
}

function crossed(points: readonly Point[], side: (at: Point) => number): { readonly at: Point; readonly next: number } {
  const next = points.findIndex((at, one) => side(points[one - 1] ?? at) >= 0 && side(at) < 0);
  const [before, after] = [points[next - 1], points[next]];
  if (before === undefined || after === undefined) {
    throw new Error("The line round a Bubble or its circle never crosses to its other side");
  }
  const share = side(before) / (side(before) - side(after));
  return { at: { x: before.x + (after.x - before.x) * share, y: before.y + (after.y - before.y) * share }, next };
}

function aroundTheFarSide(line: Line, { right, wide, high, round, within }: Sizes): void {
  const [left, foot] = [right - wide, high - within];
  if (line.at().x > right - round) {
    line.to({ x: right - within, y: high - round });
    line.turn(round - within, { x: right - round, y: foot });
  }
  line.to({ x: left + round, y: foot });
  line.turn(round - within, { x: left + within, y: high - round });
  line.to({ x: left + within, y: round });
  line.turn(round - within, { x: left + round, y: within });
}

interface Melting {
  readonly middle: number;
  readonly outside: Melted["outside"];
  readonly besideCircle: (at: Point) => number;
  readonly faces: (at: Point) => boolean;
  readonly beforeNearest: (at: Point) => number;
  readonly meets: number;
}

function meltingAt(sizes: Sizes, nearness: number): Melting {
  const { right, high, round, beside, gap, circle, swellsBy, swellsAlong } = sizes;
  const middle = right + gap + circle - sizes.circleGoes * nearness;
  const melt = sizes.melts * (1 - (1 - nearness) ** sizes.meltsEarly);
  const swell = (gap / 2) * eased(nearness / swellsBy) * (1 - eased((nearness - swellsBy) / (1 - swellsBy)));
  const fromBubble = ({ x, y }: Point): Slope => {
    const along = (y - circle) / swellsAlong;
    const swollen = swell * Math.exp(-(along ** 2));
    const isUpper = y < high / 2;
    const corner = fromCorner({ x: x - right - swollen, y: isUpper ? -y : y - high }, isUpper ? beside : round);
    const leans = (2 * swollen * along) / swellsAlong;
    return { ...corner, down: (isUpper ? -corner.down : corner.down) + corner.across * leans };
  };
  const fromCircle = ({ x, y }: Point): Slope => {
    const far = Math.hypot(x - middle, y - circle) || 1;
    return { off: far - circle, across: (x - middle) / far, down: (y - circle) / far };
  };
  const nearest = fromBubble({ x: middle, y: circle });
  return {
    middle,
    outside: (at) => {
      const bubble = fromBubble(at);
      const other = fromCircle(at);
      const share = held((1 + (bubble.off - other.off) / melt) / 2);
      return {
        off: bubble.off + (other.off - bubble.off) * share - melt * share * (1 - share),
        across: bubble.across + (other.across - bubble.across) * share,
        down: bubble.down + (other.down - bubble.down) * share,
      };
    },
    besideCircle: (at) => fromBubble(at).off - fromCircle(at).off,
    faces: ({ x, y }) => (x - middle) * nearest.across + (y - circle) * nearest.down < 0,
    beforeNearest: ({ x, y }) => (x - middle) * nearest.down - (y - circle) * nearest.across,
    meets: (melt / 2 - (nearest.off - circle)) / 2,
  };
}

function fromCorner({ x, y }: Point, r: number): Slope {
  const [across, down] = [Math.max(x + r, 0), Math.max(y + r, 0)];
  const far = Math.hypot(across, down);
  if (far > 0) {
    return { off: far - r, across: across / far, down: down / far };
  }
  return x > y ? { off: x, across: 1, down: 0 } : { off: y, across: 0, down: 1 };
}
