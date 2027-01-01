import { type RefObject, useEffectEvent, useLayoutEffect } from "react";

export function useFocusedUntilTapped(button: RefObject<HTMLButtonElement | null>, elsewhere: () => void): void {
  const tapped = useEffectEvent((event: Event) => {
    if (event.target instanceof Node && button.current?.contains(event.target) === false) {
      elsewhere();
    }
  });
  useLayoutEffect(() => {
    const unheard = new AbortController();
    button.current?.focus({ preventScroll: true });
    button.current?.closest("main")?.addEventListener("click", tapped, { capture: true, signal: unheard.signal });
    return () => unheard.abort();
  }, [button]);
}
