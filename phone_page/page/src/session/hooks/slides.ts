import { type RefObject, useLayoutEffect } from "react";
import { useLastDrawn } from "../../look/hooks/last_drawn";
import type { Timed } from "../../look/hooks/looks";
import { slidesFrom } from "../bubble_slides";
import { slidingIn } from "../session_parts";

export function useSlides(bubble: RefObject<HTMLElement | null>, timed: Timed, drawnAs: boolean): void {
  const changes = useLastDrawn(drawnAs) !== drawnAs;
  const slides = changes && bubble.current !== null ? slidesFrom(bubble.current, slidingIn(bubble.current)) : null;
  useLayoutEffect(() => slides?.(timed));
}
