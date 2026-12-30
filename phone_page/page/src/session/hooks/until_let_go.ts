import { useState } from "react";

interface UntilLetGo<Kind, One> {
  readonly held: ReadonlyMap<Kind, One>;
  readonly letGo: (kind: Kind) => void;
}

export function useUntilLetGo<Kind, One>(now: ReadonlyMap<Kind, One>): UntilLetGo<Kind, One> {
  const [held, setHeld] = useState<ReadonlyMap<Kind, One>>(new Map());
  if ([...now.keys()].some((kind) => !held.has(kind))) {
    setHeld(new Map([...held, ...now]));
  }
  return { held, letGo: (kind) => setHeld((was) => new Map([...was].filter(([each]) => each !== kind))) };
}
