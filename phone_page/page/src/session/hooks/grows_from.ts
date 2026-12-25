import { type RefObject, useEffectEvent, useLayoutEffect } from "react";

export function useGrowsFrom(
  circle: () => Element | null,
  open: boolean,
  room: RefObject<HTMLElement | null>,
  card: RefObject<HTMLElement | null>,
): void {
  const grows = useEffectEvent((opens: boolean) => {
    const from = circle()?.getBoundingClientRect();
    if (from === undefined || room.current === null || card.current === null) {
      return;
    }
    if (opens) {
      room.current.style.setProperty("--circle-top", `${from.top}px`);
    }
    const { left, top } = room.current.getBoundingClientRect();
    const across = from.left + from.width / 2 - left - card.current.offsetLeft;
    const down = from.top + from.height / 2 - top - card.current.offsetTop;
    card.current.style.transformOrigin = `${across}px ${down}px`;
  });
  useLayoutEffect(() => grows(open), [open]);
}
