import { type RefObject, useLayoutEffect } from "react";
import { tokenNumber } from "../../look/token_values";

export function useBroughtIntoView(part: RefObject<HTMLElement | null>, open: boolean): void {
  useLayoutEffect(() => {
    if (open) {
      part.current?.scrollIntoView({ block: "nearest", behavior: tokenNumber("--moves") === 0 ? "instant" : "smooth" });
    }
  }, [part, open]);
}
