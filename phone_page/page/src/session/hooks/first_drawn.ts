import { useRef } from "react";

export function useFirstDrawn<Drawn>(now: Drawn): Drawn {
  const first = useRef(now);
  return first.current;
}
