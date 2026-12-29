import type { RefObject } from "react";

export function useUncovered(under: RefObject<HTMLElement | null>, open: boolean): () => number {
  const tall = () => under.current?.offsetHeight ?? 0;
  const before = tall();
  return () => (open ? Math.max(before, tall()) : tall());
}
