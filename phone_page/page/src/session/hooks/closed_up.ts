import { type RefObject, useLayoutEffect } from "react";

export function useClosedUp(
  session: RefObject<HTMLElement | null>,
  gone: boolean,
  closeUp: (session: HTMLElement) => void,
): void {
  useLayoutEffect(() => {
    if (gone && session.current !== null) {
      closeUp(session.current);
    }
  });
}
