import { type RefObject, useEffectEvent, useLayoutEffect, useRef } from "react";
import type { WordsShown } from "../../core/words";
import { useLastDrawn } from "../../look/hooks/last_drawn";

export interface Says {
  readonly words: WordsShown;
  readonly unfinished: boolean;
  readonly turnsOver: boolean;
  readonly moves: boolean;
}

export interface WordsDrawn {
  readonly say: (says: Says) => void;
  readonly stop: () => void;
}

export function useWords(
  draws: (line: HTMLElement) => WordsDrawn,
  line: RefObject<HTMLElement | null>,
  { words, unfinished, translated, moves }: Omit<Says, "turnsOver"> & { readonly translated: boolean },
): void {
  const drawn = useRef<WordsDrawn | null>(null);
  const wasTranslated = useLastDrawn(translated);
  const say = useEffectEvent((says: Pick<Says, "words" | "unfinished">) =>
    drawn.current?.say({ ...says, turnsOver: translated && !wasTranslated, moves }),
  );
  useLayoutEffect(() => {
    if (line.current === null) {
      return;
    }
    const drawer = draws(line.current);
    drawn.current = drawer;
    return drawer.stop;
  }, [draws, line]);
  useLayoutEffect(() => say({ words, unfinished }), [words, unfinished]);
}
