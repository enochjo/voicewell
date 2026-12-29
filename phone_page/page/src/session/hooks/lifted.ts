import { useRef } from "react";

interface Lift {
  readonly pulledPast: boolean | null;
}

interface Lifted {
  readonly lift: Lift | null;
  readonly pulled: (farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly landed: () => void;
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
    lift: now.current,
    pulled: (farEnough) => becomes({ pulledPast: farEnough }),
    letGo: () => becomes(now.current === null ? null : LET_GO),
    landed: () => becomes(null),
  };
}
