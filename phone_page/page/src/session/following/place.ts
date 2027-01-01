import type { RowId } from "../session_parts";

const JITTER_PX = 4;
const AT_THE_END_PX = 20;

interface RowStands {
  readonly top: number;
  readonly bottom: number;
  readonly words: number;
}

export interface Standing {
  readonly from: number;
  readonly clock: number;
  readonly wide: number;
  readonly rows: ReadonlyMap<RowId, RowStands>;
}

interface WordsRead {
  readonly row: RowId;
  readonly upTo: string;
  readonly down: number;
}

export interface PageWords {
  readonly firstIn: (row: RowId, covered: number) => Pick<WordsRead, "upTo" | "down"> | null;
  readonly downTo: (read: WordsRead) => number | null;
}

type Keeps =
  | { readonly kind: "the newest" }
  | {
      readonly kind: "their place" | "on the way to the newest";
      readonly stood: Standing;
      readonly left: number;
      readonly read: WordsRead | null;
    };

export type PlaceKept =
  | { readonly shown: "the start-up"; readonly keeps: Keeps; readonly conversation: Keeps }
  | { readonly shown: "the conversation"; readonly keeps: Keeps };

export interface Measured {
  readonly conversing: boolean;
  readonly rows: Standing["rows"];
  readonly clock: number;
  readonly wide: number;
  readonly end: number;
  readonly pageWords: PageWords;
}

interface Scrolled {
  readonly stands: Standing;
  readonly by: number;
  readonly end: number;
  readonly pageWords: PageWords | typeof NOT_DRAWN;
}

export const NOT_DRAWN = "not drawn yet";

const THE_NEWEST: Keeps = { kind: "the newest" };

export const AT_FIRST: PlaceKept = { shown: "the start-up", keeps: THE_NEWEST, conversation: THE_NEWEST };

export const isPausedAt = ({ shown, keeps }: PlaceKept) => shown === "the conversation" && keeps.kind !== "the newest";

export function placeSettled(was: PlaceKept, measured: Measured): { readonly place: PlaceKept; readonly from: number } {
  const place = measured.conversing ? conversing(was) : startingUp(was);
  const { keeps } = place;
  const { rows, clock, wide, end, pageWords } = measured;
  if (keeps.kind === "the newest") {
    return { place, from: end };
  }
  const kept = keeps.read === null ? null : wordsFrom(keeps.read, measured);
  const from = kept === null || wide === keeps.stood.wide ? stillFrom(keeps.stood, measured) : kept;
  const left = end - from;
  const stood = { from, rows, clock, wide };
  const read = kept === null ? wordsRead(stood, pageWords) : keeps.read;
  return isBackAtTheEnd({ was: keeps.left, now: left })
    ? { place: { ...place, keeps: THE_NEWEST }, from: end }
    : { place: { ...place, keeps: { ...keeps, stood, left, read } }, from };
}

function conversing(was: PlaceKept): PlaceKept {
  return was.shown === "the conversation" ? was : { shown: "the conversation", keeps: was.conversation };
}

function startingUp(was: PlaceKept): PlaceKept {
  return was.shown === "the start-up"
    ? { ...was, conversation: onceThere(was.conversation) }
    : { shown: "the start-up", keeps: THE_NEWEST, conversation: onceThere(was.keeps) };
}

export function placeScrolled(place: PlaceKept, { stands, by, end, pageWords }: Scrolled): PlaceKept {
  const { keeps } = place;
  const left = end - stands.from;
  if (keeps.kind === "the newest") {
    return by > 0 || left <= JITTER_PX
      ? place
      : { ...place, keeps: { kind: "their place", stood: stands, left, read: wordsRead(stands, pageWords) } };
  }
  if (isBackAtTheEnd({ was: keeps.left, now: left })) {
    return { ...place, keeps: THE_NEWEST };
  }
  const kind = left <= keeps.left ? keeps.kind : "their place";
  return { ...place, keeps: { kind, stood: stands, left, read: wordsRead(stands, pageWords) } };
}

export const placeLeft = (place: PlaceKept): PlaceKept =>
  place.keeps.kind === "the newest" ? place : { ...place, keeps: { ...place.keeps, kind: "on the way to the newest" } };

export const placeRested = (place: PlaceKept): PlaceKept => ({ ...place, keeps: onceThere(place.keeps) });

const onceThere = (keeps: Keeps): Keeps => (keeps.kind === "on the way to the newest" ? THE_NEWEST : keeps);

const isBackAtTheEnd = ({ was, now }: { readonly was: number; readonly now: number }) =>
  now < was && now <= AT_THE_END_PX;

export function stillFrom(
  { from, clock, rows: were }: Standing,
  { rows, end }: Pick<Measured, "rows" | "end">,
): number {
  const remain = [...were].flatMap(([id, was]) => {
    const now = rows.get(id);
    return now === undefined ? [] : [{ was, now }];
  });
  const held = remain.find(({ was }) => was.bottom > from + clock) ?? remain.at(-1);
  const moved = held === undefined ? 0 : held.now.words - held.was.words;
  return onThePage({ from: from + moved, end });
}

function wordsFrom(read: WordsRead, { rows, clock, pageWords, end }: Measured): number | null {
  const [row, down] = [rows.get(read.row), pageWords.downTo(read)];
  return row === undefined || down === null ? null : onThePage({ from: row.top + down - read.down - clock, end });
}

function wordsRead({ from, clock, rows }: Standing, pageWords: Scrolled["pageWords"]): WordsRead | null {
  const [row, stands] = [...rows].find(([, { bottom }]) => bottom > from + clock) ?? [];
  if (pageWords === NOT_DRAWN || row === undefined || stands === undefined) {
    return null;
  }
  const first = pageWords.firstIn(row, from + clock - stands.top);
  return first === null ? null : { row, upTo: first.upTo, down: stands.top + first.down - from - clock };
}

const onThePage = ({ from, end }: { readonly from: number; readonly end: number }) => Math.min(end, Math.max(0, from));
