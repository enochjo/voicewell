import type { RefObject } from "react";
import type { OnceThere, Timed } from "../../look/hooks/looks";
import { useSent } from "../../look/hooks/sent";

interface Uncovering {
  readonly under: RefObject<HTMLElement | null>;
  readonly cut: RefObject<HTMLElement | null>;
  readonly held: RefObject<HTMLElement | null>;
}

interface Folding {
  readonly open: boolean;
  readonly folds: Timed;
  readonly foldedAway: OnceThere | null;
}

export function useUncovered({ under, cut, held }: Uncovering, { open, folds, foldedAway }: Folding): void {
  const tall = () => under.current?.offsetHeight ?? 0;
  const before = tall();
  const uncovered = () => (open ? Math.max(before, tall()) : tall());
  useSent(() => [{ part: cut.current, line: uncovered(), cuts: held.current }], folds, foldedAway);
}
