import { lineShown, type TypingShown, typedShown, typingShown, type WordShown } from "../core/words";
import { timed } from "../look/motion";
import type { BubbleSlides } from "./bubble_slides";
import { pulsing } from "./pulsing";
import { partAround } from "./session_parts";

const GROWS = timed("--motion-bubble-grows", "--ease-growing");
const COMES = timed("--motion-word-comes", "--ease-slowing");
const blinks = pulsing("var(--cue-dim)", timed("--motion-cue", "--ease-gently"));

interface Drawn extends TypingShown {
  readonly gap: Node;
  readonly element: HTMLElement;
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
    holdOnly(
      line,
      now.flatMap(({ gap, element }, at) => (at === 0 ? [element] : [gap, element])),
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
      const kept = new Map(drawn.map((each) => [each.word.id, each]));
      const next = [...words, ...typed].map((word) => nextDrawn(kept.get(word.id) ?? null, word, typed.has(word)));
      const change = () => lay(typingShown(next, (each) => ({ ...each, letters: 0 })));
      if (drawn.length === 0) {
        change();
      } else {
        slides.slidesAsItChanges(partAround(line, "bubble"), GROWS, change);
      }
      for (const { element } of drawn.filter(({ word, letters }) => letters > 0 && !kept.has(word.id))) {
        COMES.plays(element, [{ opacity: "var(--fade-in-from)" }, { opacity: 1 }], 1);
      }
    },
    stands: (words) => {
      drawn = words.map((word) => newlyDrawn(word, word.says.length));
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
    return newlyDrawn(word, isTyped ? 0 : word.says.length);
  }
  const isWhole = was.letters === was.word.says.length;
  return {
    word,
    gap: was.word.apart === word.apart ? was.gap : gapBefore(word),
    element: was.element,
    letters: isWhole ? word.says.length : Math.min(was.letters, word.says.length),
  };
}

const newlyDrawn = (word: WordShown, letters: number): Drawn => ({
  word,
  gap: gapBefore(word),
  element: newWord(),
  letters,
});

function holdOnly(line: HTMLElement, nodes: readonly Node[]): void {
  const held = new Set(nodes);
  for (const node of [...line.childNodes].filter((one) => !held.has(one))) {
    node.remove();
  }
  let next = line.firstChild;
  for (const node of nodes) {
    if (node === next) {
      next = next.nextSibling;
    } else {
      line.insertBefore(node, next);
    }
  }
}

const gapBefore = ({ apart }: WordShown): Node =>
  apart ? document.createTextNode(" ") : document.createElement("wbr");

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
