import { type RefCallback, useCallback, useState } from "react";

interface Size {
  readonly width: number;
  readonly height: number;
}

export function useSize(first: Size): readonly [Size, RefCallback<HTMLElement>] {
  const [size, setSize] = useState(first);
  const measured = useCallback((element: HTMLElement) => {
    const observer = new ResizeObserver(() => setSize({ width: element.clientWidth, height: element.clientHeight }));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [size, measured];
}
