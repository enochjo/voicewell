import { useEffect, useRef } from "react";

interface Steps {
  readonly filling: boolean;
  readonly each: (step: () => void) => () => void;
  readonly seconds: () => number;
}

export function useShownAhead<Shown>(
  shownIn: (seconds: number) => Shown,
  { filling, each, seconds }: Steps,
  drawAgain: () => void,
): Shown {
  const steps = useRef<boolean>(false);
  useEffect(() => {
    if (!filling) {
      return;
    }
    const step = () => {
      steps.current = true;
      drawAgain();
    };
    step();
    return each(step);
  }, [filling, each, drawAgain]);
  return shownIn(steps.current ? seconds() : 0);
}
