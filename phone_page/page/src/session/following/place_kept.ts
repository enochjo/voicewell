import { type Laid, laidFrom, movedDown, type Rows } from "../gliding";
import { bubbleOf } from "../session_parts";

const JITTER = 4;
const AT_THE_END = 20;

type Shown = "the start-up" | "the conversation";

interface ReadersPlace {
  readonly laid: Laid;
  readonly left: number;
  readonly isLeaving: boolean;
}

type Keeps = "the newest" | ReadersPlace;

interface Settling {
  readonly conversing: boolean;
  readonly rows: Rows;
  readonly end: number;
}

interface Scrolled {
  readonly laid: Laid;
  readonly by: number;
  readonly end: number;
}

export interface PlaceKept {
  readonly settles: (settling: Settling) => number;
  readonly readerScrolled: (scrolled: Scrolled) => void;
  readonly latestAsked: () => void;
  readonly rested: () => void;
}

export function placeKept(paused: (isPaused: boolean) => void): PlaceKept {
  const places: Record<Shown, Keeps> = { "the start-up": "the newest", "the conversation": "the newest" };
  let shown: Shown = "the start-up";
  const keeps = (place: Keeps) => {
    places[shown] = place;
    paused(shown === "the conversation" && place !== "the newest");
  };
  return {
    settles: ({ conversing, rows, end }) => {
      shown = conversing ? "the conversation" : "the start-up";
      if (conversing) {
        places["the start-up"] = "the newest";
      } else {
        places["the conversation"] = onceLeft(places["the conversation"]);
      }
      const place = places[shown];
      if (place === "the newest") {
        keeps(place);
        return end;
      }
      const from = stillFrom(place.laid, { rows, end });
      const left = end - from;
      const isBack = isBackAtTheEnd(place, left);
      keeps(isBack ? "the newest" : { ...place, laid: laidFrom(from, rows), left });
      return isBack ? end : from;
    },
    readerScrolled: ({ laid, by, end }) => {
      const place = places[shown];
      const left = end - laid.from;
      if (place === "the newest") {
        keeps(by > 0 || left <= JITTER ? place : { laid, left, isLeaving: false });
      } else if (isBackAtTheEnd(place, left)) {
        keeps("the newest");
      } else {
        keeps({ laid, left, isLeaving: place.isLeaving && left <= place.left });
      }
    },
    latestAsked: () => {
      const place = places[shown];
      keeps(place === "the newest" ? place : { ...place, isLeaving: true });
    },
    rested: () => keeps(onceLeft(places[shown])),
  };
}

const onceLeft = (place: Keeps): Keeps => (place !== "the newest" && place.isLeaving ? "the newest" : place);

const isBackAtTheEnd = (was: ReadersPlace, left: number) => left < was.left && left <= AT_THE_END;

export function stillFrom(laid: Laid, { rows, end }: Pick<Settling, "rows" | "end">): number {
  const isInView = ([, { bottom }]: readonly [HTMLElement, { readonly bottom: number }]) => bottom > laid.from;
  const first = [...laid.rows].find(isInView);
  const was = first === undefined || rows.has(first[0]) ? laid : drawnAnew(laid, rows);
  const remain = [...was.rows].filter(([row]) => rows.has(row));
  const nearest = remain.find(isInView) ?? remain.at(-1);
  const from = nearest === undefined ? laid.from : laid.from + movedDown(nearest[0], { was, rows });
  return Math.min(end, Math.max(0, from));
}

function drawnAnew(laid: Laid, rows: Rows): Laid {
  const now = new Map([...rows.keys()].map((row) => [bubbleOf(row) ?? row, row]));
  const anew = <Kept>(were: ReadonlyMap<HTMLElement, Kept>) =>
    new Map([...were].map(([row, kept]) => [now.get(bubbleOf(row) ?? row) ?? row, kept]));
  return { ...laid, rows: anew(laid.rows), insides: anew(laid.insides) };
}
