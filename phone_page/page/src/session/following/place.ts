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
  readonly rows: ReadonlyMap<RowId, RowStands>;
}

type Keeps =
  | { readonly kind: "the newest" }
  | { readonly kind: "their place" | "on the way to the newest"; readonly stood: Standing; readonly left: number };

export type PlaceKept =
  | { readonly shown: "the start-up"; readonly keeps: Keeps; readonly conversation: Keeps }
  | { readonly shown: "the conversation"; readonly keeps: Keeps };

export interface Measured {
  readonly conversing: boolean;
  readonly rows: Standing["rows"];
  readonly clock: number;
  readonly end: number;
}

interface Scrolled {
  readonly stands: Standing;
  readonly by: number;
  readonly end: number;
}

const THE_NEWEST: Keeps = { kind: "the newest" };

export const AT_FIRST: PlaceKept = { shown: "the start-up", keeps: THE_NEWEST, conversation: THE_NEWEST };

export const isPausedAt = ({ shown, keeps }: PlaceKept) => shown === "the conversation" && keeps.kind !== "the newest";

export function placeSettled(was: PlaceKept, measured: Measured): { readonly place: PlaceKept; readonly from: number } {
  const place = measured.conversing ? conversing(was) : startingUp(was);
  const { keeps } = place;
  const { rows, clock, end } = measured;
  if (keeps.kind === "the newest") {
    return { place, from: end };
  }
  const from = stillFrom(keeps.stood, measured);
  const left = end - from;
  return isBackAtTheEnd({ was: keeps.left, now: left })
    ? { place: { ...place, keeps: THE_NEWEST }, from: end }
    : { place: { ...place, keeps: { ...keeps, stood: { from, rows, clock }, left } }, from };
}

function conversing(was: PlaceKept): PlaceKept {
  return was.shown === "the conversation" ? was : { shown: "the conversation", keeps: was.conversation };
}

function startingUp(was: PlaceKept): PlaceKept {
  return was.shown === "the start-up"
    ? { ...was, conversation: onceThere(was.conversation) }
    : { shown: "the start-up", keeps: THE_NEWEST, conversation: onceThere(was.keeps) };
}

export function placeScrolled(place: PlaceKept, { stands, by, end }: Scrolled): PlaceKept {
  const { keeps } = place;
  const left = end - stands.from;
  if (keeps.kind === "the newest") {
    return by > 0 || left <= JITTER_PX ? place : { ...place, keeps: { kind: "their place", stood: stands, left } };
  }
  if (isBackAtTheEnd({ was: keeps.left, now: left })) {
    return { ...place, keeps: THE_NEWEST };
  }
  const kind = left <= keeps.left ? keeps.kind : "their place";
  return { ...place, keeps: { kind, stood: stands, left } };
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
  return Math.min(end, Math.max(0, from + moved));
}
