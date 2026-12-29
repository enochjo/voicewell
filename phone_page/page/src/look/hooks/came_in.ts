import { type RefObject, useLayoutEffect, useRef } from "react";
import { type Look, lookOf, type Timed } from "./looks";

export interface Arrival extends Timed {
  readonly from: Partial<Readonly<Record<Look, string | number>>>;
}

const LOOKS: readonly Look[] = ["opacity", "transform", "backgroundColor"];

export function useCameIn(element: RefObject<HTMLElement | null>, arrival: Arrival | null): void {
  const first = useRef(arrival);
  useLayoutEffect(() => {
    const drawn = element.current;
    const comes = first.current;
    if (drawn !== null && comes !== null) {
      const { from } = comes;
      const to = LOOKS.filter((look) => look in from).map((look) => [look, lookOf(drawn, look)]);
      comes.plays(drawn, [from, Object.fromEntries(to)], 1);
    }
  }, [element]);
}
