import { useLayoutEffect, useRef } from "react";
import { arrived, lookOf, type OnceThere, type Timed } from "./looks";

export interface Stands {
  readonly part: HTMLElement | null;
  readonly line: "top" | "bottom" | number;
  readonly cuts: HTMLElement | null;
}

export function useSent(stands: () => readonly Stands[], timed: Timed | null, there: OnceThere | null): void {
  const sent = useRef(new WeakMap<HTMLElement, { readonly by: number; readonly motion: Animation }>());
  const stood = new Map(linesDown(stands()));
  useLayoutEffect(() => {
    const goes = linesDown(stands()).flatMap(([part, down]) => {
      const was = stood.get(part);
      if (was === undefined || was === down || timed === null) {
        return [];
      }
      const last = sent.current.get(part);
      const left = last === undefined ? 0 : last.by * (1 - (last.motion.effect?.getComputedTiming().progress ?? 1));
      last?.motion.cancel();
      const by = was - down + left;
      const rests = new DOMMatrix(lookOf(part, "transform")).m42;
      const at = (y: number): Keyframe => ({ transform: `translateY(${y}px)` });
      const motion = timed.plays(part, [at(rests + by), at(rests)], 1);
      sent.current.set(part, { by, motion });
      return [motion];
    });
    let going = goes.length;
    const landed = () => {
      going -= 1;
      if (going === 0) {
        arrived(there);
      }
    };
    for (const motion of goes) {
      motion.addEventListener("finish", landed);
    }
  });
}

function linesDown(stands: readonly Stands[]): readonly (readonly [part: HTMLElement, down: number])[] {
  return stands.flatMap(({ part, line, cuts }) => {
    if (part === null) {
      return [];
    }
    const down = typeof line === "number" ? line : part.getBoundingClientRect()[line];
    return cuts ? [[part, down] as const, [cuts, -down] as const] : [[part, down] as const];
  });
}
