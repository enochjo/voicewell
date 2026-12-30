import { type RefObject, useEffectEvent, useLayoutEffect } from "react";

export function useFocusPassedOn(
  from: RefObject<HTMLElement | null>,
  to: () => HTMLElement | undefined,
  goes: boolean,
): void {
  const passesOn = useEffectEvent(() => {
    const next = document.activeElement === from.current ? to() : undefined;
    if (next !== undefined) {
      next.tabIndex = -1;
      next.focus({ preventScroll: true });
    }
  });
  useLayoutEffect(() => {
    if (goes) {
      passesOn();
    }
  }, [goes]);
}
