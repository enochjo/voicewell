import { type RefObject, useEffect, useEffectEvent } from "react";
import type { Told } from "../../core/happening";

export function useTapped(element: RefObject<HTMLElement | null>, tapped: (() => Told) | null): void {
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
