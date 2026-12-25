import { useLayoutEffect } from "react";

export function useResized(size: () => number, resized: (before: number, now: number) => void): void {
  const before = size();
  useLayoutEffect(() => {
    const now = size();
    if (now !== before) {
      resized(before, now);
    }
  });
}
