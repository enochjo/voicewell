import { type RefObject, useState } from "react";
import { useChanged } from "../../look/hooks/changed";
import type { Timed } from "../../look/hooks/looks";

export function useGrown(label: RefObject<HTMLElement | null>, ready: boolean, saysItsOwn: Timed): boolean {
  const [grown, setGrown] = useState(ready);
  useChanged(label, { look: "opacity", ...saysItsOwn, there: () => setGrown(ready) }, ready);
  return ready && grown;
}
