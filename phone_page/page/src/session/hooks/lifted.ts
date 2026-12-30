import { useState } from "react";

interface Lifted {
  readonly lifted: boolean;
  readonly pulledPast: boolean | null;
  readonly pulled: (farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly landed: () => void;
}

export function useLifted(out: boolean): Lifted {
  const [lifted, setLifted] = useState(out);
  const [pulledPast, setPulledPast] = useState<boolean | null>(null);
  if (out && !lifted) {
    setLifted(true);
  }
  return {
    lifted,
    pulledPast,
    pulled: (farEnough) => {
      setLifted(true);
      setPulledPast(farEnough);
    },
    letGo: () => setPulledPast(null),
    landed: () => setLifted(false),
  };
}
