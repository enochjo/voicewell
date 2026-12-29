import { type RefObject, useLayoutEffect } from "react";
import type { Timed } from "../../look/hooks/looks";

export function useClosedUp(
  session: RefObject<HTMLElement | null>,
  goes: Timed | null,
  closeUp: (session: HTMLElement) => void,
): void {
  useLayoutEffect(() => {
    if (goes !== null && session.current !== null) {
      closeUp(session.current);
    }
  });
}
