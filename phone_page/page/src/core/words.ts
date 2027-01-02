import type { Words } from "../wire/session_messages";

export interface WordShown {
  readonly id: number;
  readonly says: string;
  readonly apart: boolean;
  readonly inDoubt: boolean;
}

type Word = Omit<WordShown, "id">;

const segments = new Intl.Segmenter(undefined, { granularity: "word" });
const BREAKS_ANYWHERE = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;
const UNSPACED = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Khmer}]/u;

const LETTER = /[\p{L}\p{M}\p{N}]/gu;
const UNSPACED_FADES_ABOVE = 0.5;

export const lettersOf = (words: string) => words.toLowerCase().replaceAll(/[^\p{L}\p{M}\p{N}]/gu, "");

export const plain = (words: Words) => words.map(({ says }) => says).join("");

export function wordsIn(words: Words): readonly Word[] {
  const doubted = words.flatMap(({ says, in_doubt }) => Array.from({ length: says.length }, () => in_doubt));
  return [...plain(words).matchAll(/\S+/g)].flatMap(({ 0: chunk, index }) => {
    let from = index;
    return cutUp(chunk).map((says, at) => {
      const letters = [...says.matchAll(LETTER)].map((letter) => doubted[from + letter.index]);
      const share = letters.filter(Boolean).length / letters.length;
      const inDoubt = share > (UNSPACED.test(says) ? UNSPACED_FADES_ABOVE : 0);
      from += says.length;
      return { says, apart: at === 0, inDoubt };
    });
  });
}

export type WordsShown = Words;

export interface PartShown {
  readonly says: string;
  readonly inDoubt: boolean;
}

export const partsShown = (words: Words): readonly PartShown[] => lineShown(wordsIn(words));

export function lineShown(words: readonly Word[]): readonly PartShown[] {
  const parts: { says: string; inDoubt: boolean }[] = [];
  for (const [at, { says, apart, inDoubt }] of words.entries()) {
    const last = parts.at(-1);
    const spaced = apart && at > 0 ? ` ${says}` : says;
    if (last?.inDoubt === inDoubt) {
      last.says += spaced;
    } else {
      parts.push({ says: spaced, inDoubt });
    }
  }
  return parts;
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

export const isShownInWholeWords = (words: Words) => !UNSPACED.test(plain(words));
