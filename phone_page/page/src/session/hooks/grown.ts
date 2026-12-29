import { useRef } from "react";

export function useGrown(
  ready: boolean,
  drawAgain: () => void,
): { readonly hasGrown: boolean; readonly grown: () => void } {
  const has = useRef(ready);
  return {
    hasGrown: has.current,
    grown: () => {
      has.current = ready;
      drawAgain();
    },
  };
}
