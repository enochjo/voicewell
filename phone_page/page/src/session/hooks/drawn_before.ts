import { useEffect, useRef } from "react";

export function useDrawnBefore(): boolean {
  const drawn = useRef(false);
  useEffect(() => {
    drawn.current = true;
  }, []);
  return drawn.current;
}
