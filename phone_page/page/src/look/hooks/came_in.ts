import { type RefObject, useLayoutEffect } from "react";
import { useAtFirst } from "./at_first";
import { type Look, lookOf, type Timed } from "./looks";

export interface Arrival extends Timed {
  readonly from: Partial<Readonly<Record<Look, string | number>>>;
}

const LOOKS: readonly Look[] = ["opacity", "transform", "backgroundColor"];

export function useCameIn(element: RefObject<HTMLElement | null>, arrival: Arrival | null): void {
  const first = useAtFirst(arrival);
  useLayoutEffect(() => {
    const drawn = element.current;
    if (drawn !== null && first !== null) {
      const { from } = first;
      const to = LOOKS.filter((look) => look in from).map((look) => [look, lookOf(drawn, look)]);
      first.plays(drawn, [from, Object.fromEntries(to)], 1);
    }
  }, [element, first]);
}
