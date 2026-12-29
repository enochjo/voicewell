import { type RefObject, useLayoutEffect } from "react";

export function useWhileItStands(
  begins: (element: HTMLElement) => () => void,
  element: RefObject<HTMLElement | null>,
  stands: boolean,
): void {
  useLayoutEffect(() => {
    if (!stands || element.current === null) {
      return;
    }
    return begins(element.current);
  }, [begins, element, stands]);
}

export function useWhileDrawn(
  begins: (element: HTMLElement) => () => void,
  element: RefObject<HTMLElement | null>,
): void {
  useLayoutEffect(() => (element.current === null ? undefined : begins(element.current)), [begins, element]);
}
