export interface Edge {
  readonly path: string;
  readonly long: number;
}

export type Point = readonly [x: number, y: number];

export interface Line {
  readonly at: () => Point;
  readonly to: (next: Point) => void;
  readonly turn: (r: number, next: Point) => void;
  readonly long: () => number;
  readonly closed: () => Edge;
}

const written = ([x, y]: Point) => `${x.toFixed(2)} ${y.toFixed(2)}`;
const between = ([x, y]: Point, [toX, toY]: Point) => Math.hypot(toX - x, toY - y);

export function lineFrom(starts: Point): Line {
  let at = starts;
  let path = `M${written(starts)}`;
  let long = 0;
  const goes = (next: Point, far: number, how: string) => {
    at = next;
    long += far;
    path += `${how}${written(next)}`;
  };
  return {
    at: () => at,
    to: (next) => goes(next, between(at, next), "L"),
    turn: (r, next) => {
      const far = 2 * r * Math.asin(Math.min(1, between(at, next) / (2 * r)));
      goes(next, far, `A${r.toFixed(2)} ${r.toFixed(2)} 0 0 1 `);
    },
    long: () => long,
    closed: () => ({ path: `${path}Z`, long: long + between(at, starts) }),
  };
}

export interface Slope {
  readonly off: number;
  readonly across: number;
  readonly down: number;
}

export interface Melted {
  readonly outside: (at: Point) => Slope;
  readonly within: number;
}

const STEP = 1;
const SHORTEST_STEP = 0.05;
const MOST_STEPS = 1000;
const SETTLES_IN = 3;
const SETTLED = 0.002;
const TURNS_LITTLE = 0.9;

export function walked({ outside, within }: Melted, starts: Point, isThere: (at: Point) => boolean): readonly Point[] {
  const settledFrom = ([x, y]: Point) => {
    let at: Point = [x, y];
    let slope = steepest(outside(at));
    for (let settling = 0; settling < SETTLES_IN; settling++) {
      const far = (slope.off + within) / slope.rises;
      at = [at[0] - slope.across * far, at[1] - slope.down * far];
      slope = steepest(outside(at));
    }
    return { at, slope };
  };
  const points: Point[] = [];
  let here = settledFrom(starts);
  while (!isThere(here.at)) {
    if (points.length === MOST_STEPS) {
      throw new Error("The line round a Bubble or its circle never gets to its end");
    }
    const { at, slope } = here;
    let step = STEP;
    do {
      here = settledFrom([at[0] - slope.down * step, at[1] + slope.across * step]);
      step /= 2;
    } while (step > SHORTEST_STEP && !(isSettled(here.slope) && turnsLittle(slope, here.slope)));
    points.push([here.at[0], Math.max(here.at[1], within)]);
  }
  return points;

  function isSettled({ off, rises }: Steepest): boolean {
    return Math.abs(off + within) < SETTLED * rises;
  }
}

interface Steepest extends Slope {
  readonly rises: number;
}

function steepest({ off, across, down }: Slope): Steepest {
  const rises = Math.hypot(across, down) || 1;
  return { off, across: across / rises, down: down / rises, rises };
}

const turnsLittle = (from: Slope, to: Slope) => from.across * to.across + from.down * to.down > TURNS_LITTLE;
