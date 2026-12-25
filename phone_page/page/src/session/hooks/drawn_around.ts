import { type RefObject, useLayoutEffect } from "react";

export interface BubbleAndCircle {
  readonly bubble: HTMLElement;
  readonly circlePlace: HTMLElement;
  readonly continues: boolean;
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
  useLayoutEffect(() => {
    if (lines.current === null || bubble.current === null || circlePlace.current === null) {
      return;
    }
    return draws(lines.current, { bubble: bubble.current, circlePlace: circlePlace.current, continues });
  }, [draws, lines, bubble, circlePlace, continues]);
}
