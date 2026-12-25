import { tokenNumber } from "../look/token_values";
import type { Outline } from "./shape_edges";

const PLACES = 3;

export interface Counts {
  readonly own: number;
  readonly joining: number;
}

export const evenCount = ({ long }: Outline) => Math.max(1, Math.round(long / tokenNumber("--dash-spacing")));

export function dashed(outline: Outline, counts: Counts): { readonly path: string; readonly dashes: string } {
  const { path, long, own, joined } = outline;
  const all = counts.own + counts.joining;
  const evenly = (at: number) => (at * long) / all;
  const centred = (own - evenly(counts.own)) / 2;
  const placed = (at: number) => {
    const past = at - counts.own;
    const apart = past <= 0 ? (at * own) / counts.own : own + (past * (long - own)) / counts.joining;
    return apart * (1 - joined) + (evenly(at) + centred) * joined;
  };
  const halfGap = tokenNumber("--dash-gap") / 2;
  const whole = Math.floor(counts.own);
  const [ahead, left] = [Math.ceil(whole / 2), counts.own - whole];
  const cells = [
    ...Array.from({ length: ahead }, (_, at) => [at, at + 1] as const),
    ...(left > 2 * halfGap ? [[ahead, ahead + left] as const] : []),
    ...Array.from(
      { length: whole + counts.joining - ahead },
      (_, at) => [ahead + left + at, ahead + left + at + 1] as const,
    ),
  ];
  let drawnTo = placed(halfGap) < 0 ? -long : 0;
  const along = cells.flatMap(([from, to]) => {
    const [starts, ends] = [placed(from + halfGap), placed(to - halfGap)];
    const parts = [starts - drawnTo, ends - starts];
    drawnTo = ends;
    return parts;
  });
  return { path: twiceAround(path), dashes: [0, ...along, long + long].map((part) => part.toFixed(PLACES)).join(" ") };
}

const twiceAround = (path: string) => `${path.slice(0, -1)}L${path.slice(1)}`;
