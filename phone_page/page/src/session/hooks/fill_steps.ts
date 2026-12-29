import { useEffect, useRef } from "react";

export function useStepping(
  filling: boolean,
  eachStep: (step: () => void) => () => void,
  drawAgain: () => void,
): boolean {
  const steps = useRef(false);
  useEffect(() => {
    if (!filling) {
      return;
    }
    const step = () => {
      steps.current = true;
      drawAgain();
    };
    step();
    return eachStep(step);
  }, [filling, eachStep, drawAgain]);
  return steps.current;
}
