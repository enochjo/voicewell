import { useRef } from "react";
import { type OnceThere, onceThere, type Whether, whether } from "../../look/hooks/looks";

interface Lift {
  readonly pulledPast: boolean | null;
}

interface Lifted {
  readonly lifted: Whether;
  readonly pointsBack: Whether;
  readonly pulled: (farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly landed: OnceThere;
}

const LET_GO: Lift = { pulledPast: null };

export function useLifted(out: boolean, drawAgain: () => void): Lifted {
  const now = useRef<Lift | null>(out ? LET_GO : null);
  if (out) {
    now.current ??= LET_GO;
  }
  const becomes = (next: Lift | null) => {
    const was = now.current;
    now.current = next;
    if ((next === null) !== (was === null) || next?.pulledPast !== was?.pulledPast) {
      drawAgain();
    }
  };
  return {
    lifted: whether(now.current !== null),
    pointsBack: whether(now.current?.pulledPast ?? out),
    pulled: (farEnough) => becomes({ pulledPast: farEnough }),
    letGo: () => becomes(now.current === null ? null : LET_GO),
    landed: onceThere(() => becomes(null)),
  };
}
