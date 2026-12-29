import { type RefObject, useLayoutEffect } from "react";
import { type SessionMotions, useSessionMotions } from "./session_motions";

export interface BubbleAndCircle {
  readonly bubble: HTMLElement;
  readonly circlePlace: HTMLElement;
  readonly continues: boolean;
  readonly motions: SessionMotions;
}

export interface Around {
  readonly bubble: RefObject<HTMLElement | null>;
  readonly circlePlace: RefObject<HTMLElement | null>;
  readonly continues: boolean;
}

type Draws = (lines: SVGSVGElement, around: BubbleAndCircle) => () => void;

export function useDrawnAround(
  draws: Draws,
  lines: RefObject<SVGSVGElement | null>,
  { bubble, circlePlace, continues }: Around,
): void {
  const motions = useSessionMotions();
  useLayoutEffect(() => {
    if (lines.current === null || bubble.current === null || circlePlace.current === null) {
      return;
    }
    return draws(lines.current, { bubble: bubble.current, circlePlace: circlePlace.current, continues, motions });
  }, [draws, lines, bubble, circlePlace, continues, motions]);
}
