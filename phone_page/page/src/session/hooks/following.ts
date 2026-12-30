import { type RefObject, useLayoutEffect, useRef } from "react";

export interface Following {
  readonly settle: () => void;
  readonly stop: () => void;
}

type Follows = (session: HTMLElement, held: () => boolean) => Following;

export function useFollowing(follows: Follows, session: RefObject<HTMLElement | null>, held: boolean): void {
  const isHeld = useRef(held);
  const following = useRef<Following | null>(null);
  useLayoutEffect(() => {
    if (session.current === null) {
      return;
    }
    following.current = follows(session.current, () => isHeld.current);
    return following.current.stop;
  }, [follows, session]);
  useLayoutEffect(() => {
    if (isHeld.current !== held) {
      isHeld.current = held;
      following.current?.settle();
    }
  }, [held]);
}
