import { useLayoutEffect } from "react";

interface Resize {
  readonly before: number;
  readonly now: number;
}

export function useResized(size: () => number, resized: (resize: Resize) => void): void {
  const before = size();
  useLayoutEffect(() => {
    const now = size();
    if (now !== before) {
      resized({ before, now });
    }
  });
}
