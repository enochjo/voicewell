import { type RefObject, useLayoutEffect } from "react";

const broughtIntoView = (part: HTMLElement | null) => part?.scrollIntoView({ block: "nearest" });

export function useBroughtIntoView(part: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => broughtIntoView(part.current), [part]);
}

export function useBroughtIntoViewOnceOpen(part: RefObject<HTMLElement | null>, open: boolean): void {
  useLayoutEffect(() => {
    if (open) {
      broughtIntoView(part.current);
    }
  }, [part, open]);
}
