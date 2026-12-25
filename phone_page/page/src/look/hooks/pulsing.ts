import { type RefObject, useLayoutEffect } from "react";
import type { Timed } from "./looks";

export function usePulsing(element: RefObject<HTMLElement | null>, to: string, { plays }: Timed, going: boolean): void {
  useLayoutEffect(() => {
    if (element.current === null || !going) {
      return;
    }
    const pulse = [{ opacity: 1 }, { opacity: to }, { opacity: 1 }];
    const motion = plays(element.current, pulse, Number.POSITIVE_INFINITY);
    return () => motion.pause();
  }, [element, to, plays, going]);
}
