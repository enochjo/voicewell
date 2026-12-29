import { useCallback, useRef } from "react";
import { isShownInWholeWords } from "../core/words";
import { useCameIn } from "../look/hooks/came_in";
import type { Whether } from "../look/hooks/looks";
import { FADES_IN } from "../look/motion";
import { TranslatedIcon } from "../parts/icons";
import { useSessionMotions } from "./hooks/session_motions";
import { useWords } from "./hooks/words";
import { markedAs } from "./session_parts";
import { drawnIn } from "./words_drawn";
import "./words.css";

export function Words({
  says: { words, unfinished },
  original,
  comes,
}: {
  readonly says: { readonly words: string; readonly unfinished: boolean };
  readonly original: boolean | null;
  readonly comes: Whether;
}) {
  const line = useRef<HTMLSpanElement>(null);
  const translated = original !== null;
  const { slides } = useSessionMotions();
  const draws = useCallback((element: HTMLElement) => drawnIn(element, slides), [slides]);
  useWords(draws, line, { words, unfinished, translated, comes });
  const looks = ["words", translated && "translated", isShownInWholeWords(words) && "in-whole-words"];
  return (
    <div dir="auto" {...markedAs("said")}>
      <span className={looks.filter(Boolean).join(" ")} ref={line} />
      {original === null ? null : <ShowsOriginal shown={original} comes={comes} />}
    </div>
  );
}

function ShowsOriginal({ shown, comes }: { readonly shown: boolean; readonly comes: Whether }) {
  const icon = useRef<HTMLButtonElement>(null);
  useCameIn(icon, FADES_IN, comes);
  return (
    <button
      type="button"
      className="shows-original"
      aria-label="Words as heard"
      aria-expanded={shown}
      ref={icon}
      {...markedAs("shows original")}
    >
      <TranslatedIcon />
    </button>
  );
}
