import { lineShown, typedShown, type WordShown } from "../core/words";
import { timed } from "../look/motion";
import type { BubbleSlides } from "./bubble_slides";
import { pulsing } from "./pulsing";
import { type Crossing, goingIn, movesOn } from "./word_motions";

const blinks = pulsing("var(--cue-dim)", timed("--motion-cue", "--ease-gently"));

interface Drawn {
  readonly word: WordShown;
  readonly element: HTMLElement;
  readonly letters: number;
}

export interface WordLine {
  readonly words: () => readonly WordShown[];
  readonly untyped: () => number;
  readonly comes: (words: readonly WordShown[], typed: ReadonlySet<WordShown>) => void;
  readonly stands: (words: readonly WordShown[]) => void;
  readonly types: () => (letters: number) => void;
  readonly rests: () => void;
  readonly stop: () => void;
}

export function wordLine(line: HTMLElement, slides: BubbleSlides, isUnfinished: () => boolean): WordLine {
  const cue = cueIn(line);
  let drawn: readonly Drawn[] = [];
  const writes = (now: readonly Drawn[]) => {
    drawn = now;
    for (const each of now) {
      write(each);
    }
    cue.after(now.findLast(({ letters }) => letters > 0)?.element ?? null);
  };
  const lay = (now: readonly Drawn[]) => {
    const going = goingIn(line);
    line.replaceChildren(
      ...now.flatMap(({ word, element }, at) => [...(at === 0 ? [] : [gapBefore(word)]), element]),
      ...going,
    );
    writes(now);
  };
  const rests = () => {
    const says = lineShown(drawn.map(({ word }) => word));
    if (!isUnfinished() && (line.childElementCount > 0 || line.textContent !== says)) {
      cue.after(null);
      line.replaceChildren(says);
    }
  };
  return {
    words: () => drawn.map(({ word }) => word),
    untyped: () => drawn.reduce((sum, { word, letters }) => sum + word.says.length - letters, 0),
    comes: (words, typed) => {
      lay(drawn);
      const [before, kept] = [drawn, new Map(drawn.map((each) => [each.word.id, each]))];
      const moves = movesOn(
        { line, slides },
        before.map(({ element }) => element),
      );
      lay([...words, ...typed].map((word) => nextDrawn(kept.get(word.id) ?? null, word, typed.has(word))));
      moves(drawn.map(standing), crossings(before, drawn));
    },
    stands: (words) => {
      drawn = words.map((word) => ({ word, element: newWord(), letters: word.says.length }));
      if (isUnfinished()) {
        lay(drawn);
      } else {
        rests();
      }
    },
    types: () => {
      const from = drawn;
      return (letters) => writes(typedOn(from, letters));
    },
    rests,
    stop: cue.stop,
  };
}

function cueIn(line: HTMLElement) {
  const cue = document.createElement("span");
  cue.className = "cue";
  let stop: () => void = () => undefined;
  return {
    after: (word: HTMLElement | null) => {
      const stood = line.contains(cue);
      if (word === null) {
        cue.remove();
        stop();
        return;
      }
      word.firstElementChild?.append(cue);
      if (!stood) {
        stop();
        stop = blinks(cue);
      }
    },
    stop: () => stop(),
  };
}

function nextDrawn(was: Drawn | null, word: WordShown, isTyped: boolean): Drawn {
  if (was === null) {
    return { word, element: newWord(), letters: isTyped ? 0 : word.says.length };
  }
  const isWhole = was.letters === was.word.says.length;
  return { word, element: was.element, letters: isWhole ? word.says.length : Math.min(was.letters, word.says.length) };
}

const gapBefore = ({ apart }: WordShown) => (apart ? " " : document.createElement("wbr"));

function newWord(): HTMLElement {
  const element = document.createElement("span");
  element.className = "word";
  const [typed, whole] = [document.createElement("span"), document.createElement("span")];
  typed.append("");
  whole.className = "untyped";
  element.append(typed, whole);
  return element;
}

function write({ word, element, letters }: Drawn): void {
  const { typed, rest } = typedShown(word, letters);
  element.classList.toggle("typing", rest?.begun ?? false);
  writeIn(element.firstElementChild?.firstChild ?? null, typed);
  writeIn(element.lastElementChild, rest?.of ?? null);
}

function writeIn(part: Node | null, words: string | null): void {
  if (part && part.textContent !== (words ?? "")) {
    part.textContent = words;
  }
}

function typedOn(from: readonly Drawn[], letters: number): readonly Drawn[] {
  let left = letters;
  return from.map((each) => {
    const typed = Math.min(left, each.word.says.length - each.letters);
    left -= typed;
    return { ...each, letters: Math.ceil(each.letters + typed) };
  });
}

const standing = ({ word, element, letters }: Drawn) => ({
  element,
  typed: letters === 0 ? null : word.says.slice(0, letters),
});

function crossings(one: readonly Drawn[], other: readonly Drawn[]): readonly Crossing[] {
  const come = newIn(other, one);
  return newIn(one, other).map((gone, at) => ({ gone, come: come[at] ?? [] }));
}

function newIn(one: readonly Drawn[], other: readonly Drawn[]): readonly Crossing["gone"][] {
  const kept = new Set(other.map(({ word }) => word.id));
  const ends = one.flatMap(({ word }, at) => (kept.has(word.id) ? [at] : []));
  const starts = [0, ...ends.map((end) => end + 1)];
  return starts.map((start, n) => one.slice(start, ends[n]).map(standing));
}
