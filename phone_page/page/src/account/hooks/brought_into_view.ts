import { type RefObject, useLayoutEffect } from "react";

export function useBroughtIntoView(part: RefObject<HTMLElement | null>, open: boolean): void {
  useLayoutEffect(() => {
    if (open) {
      part.current?.scrollIntoView({ block: "nearest" });
    }
  }, [part, open]);
}
