import { type RefObject, useLayoutEffect, useRef } from "react";

export interface Following {
  readonly endMoved: () => void;
  readonly toTheEnd: () => void;
  readonly stop: () => void;
}

type Follows = (session: HTMLElement, conversing: boolean, held: () => boolean) => Following;

export function useFollowing(
  follows: Follows,
  session: RefObject<HTMLElement | null>,
  { conversing, held }: { readonly conversing: boolean; readonly held: boolean },
): () => void {
  const isHeld = useRef(held);
  const following = useRef<Following | null>(null);
  useLayoutEffect(() => {
    if (session.current === null) {
      return;
    }
    following.current = follows(session.current, conversing, () => isHeld.current);
    return following.current.stop;
  }, [follows, session, conversing]);
  useLayoutEffect(() => {
    if (isHeld.current !== held) {
      isHeld.current = held;
      following.current?.endMoved();
    }
  }, [held]);
  return () => following.current?.toTheEnd();
}
