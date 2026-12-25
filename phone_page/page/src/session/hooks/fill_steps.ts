import { useEffect, useState } from "react";

export function useFillSteps(filling: boolean, eachStep: (step: () => void) => () => void): number {
  const [steps, setSteps] = useState(0);
  useEffect(() => {
    if (!filling) {
      return;
    }
    const step = () => setSteps((taken) => taken + 1);
    step();
    return eachStep(step);
  }, [filling, eachStep]);
  return steps;
}
