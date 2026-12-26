import { type PointerEvent as Pressed, useState } from "react";

export function useDrag(
  past: number,
  begin: (down: Pressed<HTMLElement>) => (to: PointerEvent) => void,
): { readonly dragging: boolean; readonly onPointerDown: (down: Pressed<HTMLElement>) => void } {
  const [dragging, setDragging] = useState(false);
  const onPointerDown = (down: Pressed<HTMLElement>) => {
    const held = down.currentTarget;
    const moved = begin(down);
    const followed = new AbortController();
    const listening = { signal: followed.signal };
    const move = (event: PointerEvent) => {
      const hasBegun = held.hasPointerCapture(down.pointerId);
      if (!hasBegun && Math.abs(event.clientX - down.clientX) <= past) {
        return;
      }
      if (!hasBegun) {
        held.setPointerCapture(down.pointerId);
      }
      moved(event);
    };
    const end = () => {
      followed.abort();
      setDragging(false);
    };
    setDragging(true);
    window.addEventListener("pointermove", move, listening);
    window.addEventListener("pointerup", end, listening);
    window.addEventListener("pointercancel", end, listening);
  };
  return { dragging, onPointerDown };
}
