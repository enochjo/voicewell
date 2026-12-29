import { type RefObject, useLayoutEffect, useRef } from "react";
import { isSo, type Look, lookOf, type Timed, type Whether } from "./looks";

export interface Arrival extends Timed {
  readonly from: Partial<Readonly<Record<Look, string | number>>>;
}

const restsAt = (drawn: HTMLElement, { opacity, transform, backgroundColor }: Arrival["from"]): Keyframe => ({
  ...(opacity === undefined ? {} : { opacity: lookOf(drawn, "opacity") }),
  ...(transform === undefined ? {} : { transform: lookOf(drawn, "transform") }),
  ...(backgroundColor === undefined ? {} : { backgroundColor: lookOf(drawn, "backgroundColor") }),
});

export function useCameIn(element: RefObject<HTMLElement | null>, arrival: Arrival, comes: Whether): void {
  const first = useRef(isSo(comes) ? arrival : null);
  useLayoutEffect(() => {
    const drawn = element.current;
    const arrives = first.current;
    if (drawn !== null && arrives !== null) {
      arrives.plays(drawn, [arrives.from, restsAt(drawn, arrives.from)], 1);
    }
  }, [element]);
}
