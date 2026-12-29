export interface WordShown {
  readonly id: number;
  readonly says: string;
  readonly apart: boolean;
}

type Word = Omit<WordShown, "id">;

const segments = new Intl.Segmenter(undefined, { granularity: "word" });
const BREAKS_ANYWHERE = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;
const UNSPACED = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Khmer}]/u;

export const lettersOf = (words: string) => words.toLowerCase().replaceAll(/[^\p{L}\p{M}\p{N}]/gu, "");

export function wordsIn(text: string): readonly Word[] {
  return text
    .split(/\s+/)
    .filter((chunk) => chunk !== "")
    .flatMap((chunk) => cutUp(chunk).map((says, at) => ({ says, apart: at === 0 })));
}

function cutUp(chunk: string): readonly string[] {
  if (!UNSPACED.test(chunk)) {
    return [chunk];
  }
  const words: string[] = [];
  let last = "";
  for (const piece of [...segments.segment(chunk)].flatMap(breakable)) {
    if (UNSPACED.test(piece) && lettersOf(last) !== "") {
      words.push(last);
      last = piece;
    } else {
      last += piece;
    }
  }
  return [...words, last];
}

const breakable = ({ segment }: Intl.SegmentData) => (BREAKS_ANYWHERE.test(segment) ? [...segment] : [segment]);

export function lineShown(words: readonly Word[]): string {
  return words.map(({ says, apart }, at) => (apart && at > 0 ? ` ${says}` : says)).join("");
}

interface LettersTyped {
  readonly typed: string;
  readonly whole: string;
  readonly isPartTyped: boolean;
}

export function typedShown({ says }: Pick<Word, "says">, letters: number): LettersTyped {
  const isWhole = letters >= says.length;
  return { typed: says.slice(0, letters), whole: isWhole ? "" : says, isPartTyped: letters > 0 && !isWhole };
}

export interface TypingShown {
  readonly word: WordShown;
  readonly letters: number;
}

export function typingShown<Typed extends TypingShown>(words: readonly Typed[]): readonly Typed[] {
  const typing = words.findIndex(({ word, letters }) => letters < word.says.length);
  return words.map((each, at) => (typing !== -1 && at > typing ? { ...each, letters: 0 } : each));
}

export const isShownFromTheRight = (says: string) => /^\P{L}*\p{Script=Arabic}/u.test(says);

export const isShownInWholeWords = (says: string) => !UNSPACED.test(says);
