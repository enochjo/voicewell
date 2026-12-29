import { type RefObject, useLayoutEffect, useRef } from "react";
import { type Look, lookOf, type Timed } from "./looks";

export interface Arrival extends Timed {
  readonly from: Partial<Readonly<Record<Look, string | number>>>;
}

const restsAt = (drawn: HTMLElement, { opacity, transform, backgroundColor }: Arrival["from"]): Keyframe => ({
  ...(opacity === undefined ? {} : { opacity: lookOf(drawn, "opacity") }),
  ...(transform === undefined ? {} : { transform: lookOf(drawn, "transform") }),
  ...(backgroundColor === undefined ? {} : { backgroundColor: lookOf(drawn, "backgroundColor") }),
});

export function useCameIn(element: RefObject<HTMLElement | null>, arrival: Arrival | null): void {
  const first = useRef(arrival);
  useLayoutEffect(() => {
    const drawn = element.current;
    const comes = first.current;
    if (drawn !== null && comes !== null) {
      comes.plays(drawn, [comes.from, restsAt(drawn, comes.from)], 1);
    }
  }, [element]);
}
