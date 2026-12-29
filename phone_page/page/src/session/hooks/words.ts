import { type RefObject, useEffectEvent, useLayoutEffect, useRef } from "react";
import { useLastDrawn } from "../../look/hooks/last_drawn";
import { isSo, type Whether } from "../../look/hooks/looks";

export interface Says {
  readonly words: string;
  readonly unfinished: boolean;
  readonly turnsOver: boolean;
  readonly moves: boolean;
}

export interface WordsDrawn {
  readonly say: (says: Says) => void;
  readonly stop: () => void;
}

interface DrawnWith extends Pick<Says, "words" | "unfinished"> {
  readonly translated: boolean;
  readonly comes: Whether;
}

export function useWords(
  draws: (line: HTMLElement) => WordsDrawn,
  line: RefObject<HTMLElement | null>,
  { words, unfinished, translated, comes }: DrawnWith,
): void {
  const moves = isSo(comes);
  const drawn = useRef<WordsDrawn | null>(null);
  const wasTranslated = useLastDrawn(translated);
  const say = useEffectEvent((says: Pick<Says, "words" | "unfinished">) =>
    drawn.current?.say({ ...says, turnsOver: translated && !wasTranslated, moves }),
  );
  const standsAtFirst = useEffectEvent((element: HTMLElement) => {
    if (!moves) {
      element.replaceChildren(words);
    }
  });
  useLayoutEffect(() => {
    if (line.current === null) {
      return;
    }
    standsAtFirst(line.current);
    const drawer = draws(line.current);
    drawn.current = drawer;
    return drawer.stop;
  }, [draws, line]);
  useLayoutEffect(() => say({ words, unfinished }), [words, unfinished]);
}
