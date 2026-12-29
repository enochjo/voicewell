import { type RefObject, useLayoutEffect, useRef } from "react";
import type { Told } from "../../core/happening";

export interface Pulled {
  readonly able: boolean;
  readonly out: boolean;
  readonly moved: (share: number, farEnough: boolean) => void;
  readonly letGo: () => void;
  readonly tapped: (goes: { readonly out: boolean }) => Told;
}

export interface Pulling {
  readonly giveUp: () => void;
  readonly stop: () => void;
}

export interface MenuAndTab {
  readonly menu: RefObject<HTMLElement | null>;
  readonly tab: RefObject<HTMLElement | null>;
}

type Pulls = (parts: MenuAndTab, pulled: () => Pulled) => Pulling;

export function usePull(pulls: Pulls, { menu, tab }: MenuAndTab, pulled: Pulled): void {
  const now = useRef(pulled);
  const pulling = useRef<Pulling | null>(null);
  useLayoutEffect(() => {
    now.current = pulled;
    if (!pulled.able) {
      pulling.current?.giveUp();
    }
  });
  useLayoutEffect(() => {
    pulling.current = pulls({ menu, tab }, () => now.current);
    return pulling.current.stop;
  }, [pulls, menu, tab]);
}
