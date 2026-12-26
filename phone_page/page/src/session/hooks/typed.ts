import { useLayoutEffect, useRef, useState } from "react";

export interface Stretch {
  readonly from: number;
  readonly to: number;
}

type Types = (stretch: Stretch, typed: (letters: number) => void) => () => void;

export function useTyped(text: string, typesIn: boolean, types: Types): number {
  const typed = useRef({ text, letters: typesIn ? 0 : text.length });
  if (typed.current.text !== text) {
    typed.current = { text, letters: Math.min(typed.current.letters, text.length) };
  }
  const [, redraw] = useState(0);
  useLayoutEffect(
    () =>
      types({ from: typed.current.letters, to: text.length }, (letters) => {
        typed.current = { text, letters };
        redraw((count) => count + 1);
      }),
    [text, types],
  );
  return Math.ceil(typed.current.letters);
}
