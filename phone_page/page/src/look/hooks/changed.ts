import { type RefObject, useLayoutEffect, useRef } from "react";
import { useLastDrawn } from "./last_drawn";
import { arrived, type Look, lookOf, type OnceThere, type Timed, type Whether } from "./looks";

interface LookChange extends Timed {
  readonly look: Look;
  readonly there: OnceThere | null;
}

interface Holding {
  readonly at: (look: string) => void;
  readonly letGo: () => void;
}

export function useChanged<Drawn extends string | number | boolean | Whether>(
  element: RefObject<HTMLElement | null>,
  { look, plays, there }: LookChange,
  drawnAs: Drawn,
): Holding {
  const isHeld = useRef<boolean>(false);
  const lastDrawnAs = useLastDrawn(drawnAs);
  const goes = (from: string | null) => {
    const drawn = element.current;
    if (drawn === null || from === null) {
      return;
    }
    stop(drawn, look);
    if (isHeld.current) {
      isHeld.current = false;
      drawn.style[look] = "";
    }
    const to = lookOf(drawn, look);
    if (from === to) {
      arrived(there);
      return;
    }
    plays(drawn, [{ [look]: from }, { [look]: to }], 1).addEventListener("finish", () => arrived(there));
  };
  const before = element.current === null ? null : lookOf(element.current, look);
  useLayoutEffect(() => {
    if (!Object.is(lastDrawnAs, drawnAs)) {
      goes(before);
    }
  });
  useLayoutEffect(() => () => stop(element.current, look), [element, look]);
  return {
    at: (held) => {
      stop(element.current, look);
      if (element.current !== null) {
        isHeld.current = true;
        element.current.style[look] = held;
      }
    },
    letGo: () => goes(element.current === null ? null : lookOf(element.current, look)),
  };
}

function stop(element: HTMLElement | null, look: Look): void {
  for (const motion of element?.getAnimations() ?? []) {
    if (motion.effect instanceof KeyframeEffect && motion.effect.getKeyframes().some((frame) => look in frame)) {
      motion.cancel();
    }
  }
}
