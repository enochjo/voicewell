import { type RefObject, useLayoutEffect } from "react";
import { useLastDrawn } from "../../look/hooks/last_drawn";
import type { Timed } from "../../look/hooks/looks";
import { useSessionMotions } from "./session_motions";

export function useSlides(bubble: RefObject<HTMLElement | null>, timed: Timed, drawnAs: string): void {
  const { slidesFrom } = useSessionMotions().slides;
  const changes = useLastDrawn(drawnAs) !== drawnAs;
  const slides = changes && bubble.current !== null ? slidesFrom(bubble.current) : null;
  useLayoutEffect(() => slides?.(timed));
}
