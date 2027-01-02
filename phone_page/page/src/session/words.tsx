import { createElement, Fragment, useRef } from "react";
import { isShownInWholeWords, partsShown, type WordsShown } from "../core/words";
import { useAtFirst } from "../look/hooks/at_first";
import { useCameIn } from "../look/hooks/came_in";
import { FADES_IN } from "../look/motion";
import { TranslatedIcon } from "../parts/icons";
import { useWords } from "./hooks/words";
import { markedAs } from "./session_parts";
import { drawnIn } from "./words_drawn";
import "./words.css";

export function Words({
  says: { words, unfinished },
  original,
  justSaid,
}: {
  readonly says: { readonly words: WordsShown; readonly unfinished: boolean };
  readonly original: boolean | null;
  readonly justSaid: boolean;
}) {
  const line = useRef<HTMLSpanElement>(null);
  const translated = original !== null;
  const first = useAtFirst(justSaid ? [] : words);
  useWords(drawnIn, line, { words, unfinished, translated, moves: justSaid });
  const looks = ["words", translated && "translated", isShownInWholeWords(words) && "in-whole-words"];
  return (
    <div dir="auto" {...markedAs("said")}>
      <span className={looks.filter(Boolean).join(" ")} ref={line}>
        <Parts of={first} />
      </span>
      {original === null ? null : <ShowsOriginal shown={original} comes={justSaid} />}
    </div>
  );
}

export function Parts({ of: words }: { readonly of: WordsShown }) {
  const parts = partsShown(words).map(({ says, inDoubt }) =>
    inDoubt ? createElement("span", { className: "in-doubt" }, says) : says,
  );
  return createElement(Fragment, null, ...parts);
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
