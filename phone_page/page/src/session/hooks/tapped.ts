import { type RefObject, useEffect, useEffectEvent } from "react";

export function useTapped(element: RefObject<HTMLElement | null>, tapped: (() => void) | null): void {
  const heard = useEffectEvent(() => {
    if (getSelection()?.isCollapsed !== false) {
      tapped?.();
    }
  });
  const isTappable = tapped !== null;
  useEffect(() => {
    if (element.current === null || !isTappable) {
      return;
    }
    const unheard = new AbortController();
    element.current.addEventListener("click", heard, { signal: unheard.signal });
    return () => unheard.abort();
  }, [element, isTappable]);
}
