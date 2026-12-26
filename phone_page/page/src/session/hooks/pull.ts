import { type RefObject, useLayoutEffect, useRef } from "react";

export interface Pulled {
  readonly able: boolean;
  readonly out: boolean;
  readonly moved: (share: number, farEnough: boolean) => void;
  readonly letGo: (out: boolean) => void;
}

export interface Pulling {
  readonly giveUp: () => void;
  readonly stop: () => void;
}

type Pulls = (menu: RefObject<HTMLElement | null>, tab: RefObject<HTMLElement | null>, pulled: () => Pulled) => Pulling;

export function usePull(
  pulls: Pulls,
  menu: RefObject<HTMLElement | null>,
  tab: RefObject<HTMLElement | null>,
  pulled: Pulled,
): void {
  const now = useRef(pulled);
  const pulling = useRef<Pulling | null>(null);
  useLayoutEffect(() => {
    now.current = pulled;
    if (!pulled.able) {
      pulling.current?.giveUp();
    }
  });
  useLayoutEffect(() => {
    pulling.current = pulls(menu, tab, () => now.current);
    return pulling.current.stop;
  }, [pulls, menu, tab]);
}
