import { type RefObject, useLayoutEffect, useRef } from "react";
import { type OnceThere, onceThere } from "../../look/hooks/looks";

export function useInertUntilGrown(button: RefObject<HTMLElement | null>, ready: boolean): OnceThere {
  const hasGrown = useRef(ready);
  const settles = () => {
    if (button.current !== null) {
      button.current.inert = !(ready && hasGrown.current);
    }
  };
  useLayoutEffect(settles);
  return onceThere(() => {
    hasGrown.current = ready;
    settles();
  });
}
