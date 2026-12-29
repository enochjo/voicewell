export interface WordShown {
  readonly id: number;
  readonly says: string;
  readonly apart: boolean;
}

type Word = Omit<WordShown, "id">;

const segments = new Intl.Segmenter("en", { granularity: "word" });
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
  for (const piece of [...segments.segment(chunk)].flatMap(breakable)) {
    const last = words.at(-1);
    if (last === undefined || (UNSPACED.test(piece) && lettersOf(last) !== "")) {
      words.push(piece);
    } else {
      words[words.length - 1] = last + piece;
    }
  }
  return words;
}

const breakable = ({ segment }: Intl.SegmentData) => (BREAKS_ANYWHERE.test(segment) ? [...segment] : [segment]);

export function lineShown(words: readonly Word[]): string {
  return words.map(({ says, apart }, at) => (apart && at > 0 ? ` ${says}` : says)).join("");
}

interface LettersTyped {
  readonly typed: string;
  readonly rest: { readonly of: string; readonly begun: boolean } | null;
}

export function typedShown({ says }: Pick<Word, "says">, letters: number): LettersTyped {
  return { typed: says.slice(0, letters), rest: letters >= says.length ? null : { of: says, begun: letters > 0 } };
}

export interface TypingShown {
  readonly word: WordShown;
  readonly letters: number;
}

export function typingShown<Typed extends TypingShown>(
  words: readonly Typed[],
  untyped: (word: Typed) => Typed,
): readonly Typed[] {
  const typing = words.findIndex(({ word, letters }) => letters < word.says.length);
  return words.map((each, at) => (typing !== -1 && at > typing ? untyped(each) : each));
}

export const isShownFromTheRight = (says: string) => /^\P{L}*\p{Script=Arabic}/u.test(says);

export const isShownInWholeWords = (says: string) => !UNSPACED.test(says);
