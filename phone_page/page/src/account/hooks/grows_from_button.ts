import { type RefObject, useLayoutEffect, useRef } from "react";
import { FOLDS } from "../../look/motion";
import { asButton, asCard, type Measures } from "../outline";

const FILLED: Keyframe = { backgroundColor: "var(--panel)", visibility: "visible" };

interface CardDrawn {
  readonly card: RefObject<HTMLElement | null>;
  readonly neck: RefObject<HTMLElement | null>;
  readonly body: RefObject<HTMLElement | null>;
}

export function useGrowsFromButton(
  button: RefObject<HTMLElement | null>,
  { card, neck, body }: CardDrawn,
  open: boolean,
): void {
  useLayoutEffect(() => {
    if (button.current !== null && neck.current !== null) {
      neck.current.style.width = `${button.current.getBoundingClientRect().width}px`;
    }
  });
  const wasOpen = useRef(open);
  const growing = useRef<Animation>(null);
  const highBefore = body.current?.offsetHeight ?? 0;
  const midway =
    card.current !== null && growing.current?.playState === "running" ? getComputedStyle(card.current).clipPath : null;
  const grows = (drawn: HTMLElement, now: Measures) => {
    const [from, to] = open
      ? [asButton(now), asCard(now)]
      : [asCard({ ...now, cardBottom: highBefore }), asButton(now)];
    growing.current?.cancel();
    growing.current = FOLDS.plays(
      drawn,
      [
        { ...FILLED, clipPath: midway ?? from },
        { ...FILLED, clipPath: to },
      ],
      1,
    );
  };
  useLayoutEffect(() => {
    if (wasOpen.current === open || card.current === null) {
      return;
    }
    if (button.current !== null && neck.current !== null && body.current !== null) {
      wasOpen.current = open;
      grows(card.current, measured({ button: button.current, neck: neck.current, body: body.current }));
    }
  });
}

function measured({ button, neck, body }: Readonly<Record<"button" | "neck" | "body", HTMLElement>>): Measures {
  const right = body.getBoundingClientRect().width;
  const cardTop = Number.parseFloat(getComputedStyle(body).paddingTop);
  return {
    right,
    neckLeft: right - neck.getBoundingClientRect().width,
    buttonHigh: button.offsetHeight,
    cardTop,
    cardBottom: body.offsetHeight,
    cardRound: neck.offsetHeight - cardTop,
    innerRound: Number.parseFloat(getComputedStyle(neck, "::before").height),
  };
}
