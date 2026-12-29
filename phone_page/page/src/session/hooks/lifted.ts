import { useRef } from "react";

interface Lifted {
  readonly lifted: boolean;
  readonly pulledPast: boolean | null;
  readonly pulled: (farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly landed: () => void;
}

export function useLifted(out: boolean, drawAgain: () => void): Lifted {
  const now = useRef<Pick<Lifted, "lifted" | "pulledPast">>({ lifted: out, pulledPast: null });
  if (out && !now.current.lifted) {
    now.current = { ...now.current, lifted: true };
  }
  const becomes = (next: Pick<Lifted, "lifted" | "pulledPast">) => {
    if (next.lifted !== now.current.lifted || next.pulledPast !== now.current.pulledPast) {
      now.current = next;
      drawAgain();
    }
  };
  return {
    ...now.current,
    pulled: (farEnough) => becomes({ lifted: true, pulledPast: farEnough }),
    letGo: () => becomes({ ...now.current, pulledPast: null }),
    landed: () => becomes({ ...now.current, lifted: false }),
  };
}
