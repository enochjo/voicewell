import { type RefObject, useLayoutEffect, useRef, useState } from "react";

export interface Following {
  readonly holds: (held: boolean) => void;
  readonly goesToLatest: () => void;
  readonly stop: () => void;
}

export interface Follower {
  readonly held: boolean;
  readonly paused: (isPaused: boolean) => void;
}

type Follows = (session: HTMLElement, follower: Follower) => Following;

interface Followed {
  readonly isPaused: boolean;
  readonly goesToLatest: () => void;
}

export function useFollowing(follows: Follows, session: RefObject<HTMLElement | null>, held: boolean): Followed {
  const [isPaused, setPaused] = useState(false);
  const isHeld = useRef(held);
  const following = useRef<Following | null>(null);
  useLayoutEffect(() => {
    if (session.current === null) {
      return;
    }
    following.current = follows(session.current, { held: isHeld.current, paused: setPaused });
    return following.current.stop;
  }, [follows, session]);
  useLayoutEffect(() => {
    if (isHeld.current !== held) {
      isHeld.current = held;
      following.current?.holds(held);
    }
  }, [held]);
  return { isPaused, goesToLatest: () => following.current?.goesToLatest() };
}
