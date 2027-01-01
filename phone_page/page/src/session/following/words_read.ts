import { partIn, type RowId, rowId, rowsOf } from "../session_parts";
import type { PageWords } from "./place";

interface Character {
  readonly text: Text;
  readonly at: number;
  readonly is: string;
}

export function wordsIn(session: HTMLElement): PageWords {
  const bubbleOf = (id: RowId) => {
    const row = rowsOf(session).find((each) => rowId(each) === id);
    return row === undefined ? null : (partIn(row, "bubble") ?? row);
  };
  return {
    firstIn: (id, covered) => {
      const bubble = bubbleOf(id);
      return bubble === null ? null : firstBelow(bubble, covered);
    },
    downTo: ({ row, upTo }) => {
      const bubble = bubbleOf(row);
      return bubble === null ? null : downTo(bubble, upTo);
    },
  };
}

function firstBelow(bubble: HTMLElement, covered: number): ReturnType<PageWords["firstIn"]> {
  const characters = charactersIn(bubble);
  const downAt = downIn(bubble);
  const coveredAmong = (some: readonly Character[]): number => {
    if (some.length === 0) {
      return 0;
    }
    const middle = Math.floor(some.length / 2);
    return downAt(some[middle]) < covered
      ? middle + 1 + coveredAmong(some.slice(middle + 1))
      : coveredAmong(some.slice(0, middle));
  };
  const first = coveredAmong(characters);
  const read = downAt(characters[first]) < bubble.offsetHeight ? first : first - 1;
  return characters[read] === undefined
    ? null
    : { upTo: saidBy(characters.slice(0, read + 1)), down: downAt(characters[read]) };
}

function downTo(bubble: HTMLElement, upTo: string): number | null {
  const characters = charactersIn(bubble);
  const read = [...upTo].length;
  return saidBy(characters.slice(0, read)) === upTo ? downIn(bubble)(characters[read - 1]) : null;
}

const saidBy = (characters: readonly Character[]) => characters.map(({ is }) => is).join("");

function charactersIn(bubble: HTMLElement): readonly Character[] {
  const walker = document.createTreeWalker(bubble, NodeFilter.SHOW_TEXT);
  const characters: Character[] = [];
  while (walker.nextNode() !== null) {
    const text = walker.currentNode;
    if (text instanceof Text) {
      characters.push(...[...text.data.matchAll(/\S/gu)].map(({ 0: is, index }) => ({ text, at: index, is })));
    }
  }
  return characters;
}

function downIn(bubble: HTMLElement): (character: Character | undefined) => number {
  const { top } = bubble.getBoundingClientRect();
  const stands = document.createRange();
  return (character) => {
    if (character === undefined) {
      return Number.POSITIVE_INFINITY;
    }
    const { text, at, is } = character;
    stands.setStart(text, at);
    stands.setEnd(text, at + is.length);
    return stands.getBoundingClientRect().top - top;
  };
}
