import { useRef } from "react";
import { type OnceThere, onceThere, type Whether, whether } from "../../look/hooks/looks";

interface Lifted {
  readonly lifted: Whether;
  readonly pointsBack: Whether;
  readonly pulled: (farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly landed: OnceThere;
}

interface Lifting {
  readonly lifted: boolean;
  readonly pulledPast: boolean | null;
}

export function useLifted(out: boolean, drawAgain: () => void): Lifted {
  const now = useRef<Lifting>({ lifted: out, pulledPast: null });
  if (out && !now.current.lifted) {
    now.current = { ...now.current, lifted: true };
  }
  const becomes = (next: Lifting) => {
    if (next.lifted !== now.current.lifted || next.pulledPast !== now.current.pulledPast) {
      now.current = next;
      drawAgain();
    }
  };
  return {
    lifted: whether(now.current.lifted),
    pointsBack: whether(now.current.pulledPast ?? out),
    pulled: (farEnough) => becomes({ lifted: true, pulledPast: farEnough }),
    letGo: () => becomes({ ...now.current, pulledPast: null }),
    landed: onceThere(() => becomes({ ...now.current, lifted: false })),
  };
}
