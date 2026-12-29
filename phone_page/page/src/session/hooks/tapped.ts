import { type RefObject, useEffect, useEffectEvent } from "react";
import type { Told } from "../../core/happening";

export function useTapped(element: RefObject<HTMLElement | null>, taps: { readonly tapped: () => Told } | null): void {
  const heard = useEffectEvent(({ target }: MouseEvent) => {
    const isForAButton = target instanceof Element && target.closest("button") !== null;
    if (!isForAButton && getSelection()?.isCollapsed !== false) {
      taps?.tapped();
    }
  });
  const isTappable = taps !== null;
  useEffect(() => {
    if (element.current === null || !isTappable) {
      return;
    }
    const unheard = new AbortController();
    element.current.addEventListener("click", heard, { signal: unheard.signal });
    return () => unheard.abort();
  }, [element, isTappable]);
}
