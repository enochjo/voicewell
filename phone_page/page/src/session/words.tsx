import { useCallback, useRef } from "react";
import { isShownInWholeWords } from "../core/words";
import { useCameIn } from "../look/hooks/came_in";
import { FADES_IN } from "../look/motion";
import { worn } from "../look/worn";
import { TranslatedIcon } from "../parts/icons";
import { useFirstDrawn } from "./hooks/first_drawn";
import { useSessionMotions } from "./hooks/session_motions";
import { useWords } from "./hooks/words";
import { markedAs } from "./session_parts";
import { drawnIn } from "./words_drawn";
import "./words.css";

export function Words({
  says: { words, unfinished },
  original,
  justSaid,
}: {
  readonly says: { readonly words: string; readonly unfinished: boolean };
  readonly original: boolean | null;
  readonly justSaid: boolean;
}) {
  const line = useRef<HTMLSpanElement>(null);
  const translated = original !== null;
  const { slides } = useSessionMotions();
  const draws = useCallback((element: HTMLElement) => drawnIn(element, slides), [slides]);
  const first = useFirstDrawn(justSaid ? null : words);
  useWords(draws, line, { words, unfinished, translated, moves: justSaid });
  const looks = worn("words", translated ? "translated" : null, isShownInWholeWords(words) ? "in-whole-words" : null);
  return (
    <div dir="auto" {...markedAs("said")}>
      <span className={looks} ref={line}>
        {first}
      </span>
      {original === null ? null : <ShowsOriginal shown={original} comes={justSaid} />}
    </div>
  );
}

function ShowsOriginal({ shown, comes }: { readonly shown: boolean; readonly comes: boolean }) {
  const icon = useRef<HTMLButtonElement>(null);
  useCameIn(icon, comes ? FADES_IN : null);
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
