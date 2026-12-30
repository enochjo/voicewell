import { useState } from "react";

export function useEveryStage<Told extends { readonly stage: string }>(now: Told): readonly Told[] {
  const [told, setTold] = useState([now]);
  if (told.every(({ stage }) => stage !== now.stage)) {
    setTold([...told, now]);
  }
  return told;
}
