const JITTER = 4;
const AT_THE_END = 20;

type Shown = "the start-up" | "the conversation";

interface LaidOut<Row> {
  readonly from: number;
  readonly rows: ReadonlyMap<Row, { readonly top: number; readonly bottom: number }>;
}

export interface Drawing<Row, Its extends LaidOut<Row>> {
  readonly laidFrom: (from: number, rows: Its["rows"]) => Its;
  readonly movedDown: (row: Row, moved: { readonly was: Its; readonly rows: Its["rows"] }) => number;
  readonly foundAgain: (laid: Its, rows: Its["rows"]) => Its;
}

interface ReadersPlace<Its> {
  readonly laid: Its;
  readonly left: number;
  readonly isLeaving: boolean;
}

type Keeps<Its> = "the newest" | ReadersPlace<Its>;

interface Moved<Rows> {
  readonly rows: Rows;
  readonly end: number;
}

interface Settling<Rows> extends Moved<Rows> {
  readonly conversing: boolean;
}

interface Scrolled<Its> {
  readonly laid: Its;
  readonly by: number;
  readonly end: number;
}

export interface PlaceKept<Row, Its extends LaidOut<Row>> {
  readonly settles: (settling: Settling<Its["rows"]>) => number;
  readonly stillFrom: (laid: Its, moved: Moved<Its["rows"]>) => number;
  readonly readerScrolled: (scrolled: Scrolled<Its>) => void;
  readonly latestAsked: () => void;
  readonly rested: () => void;
}

export function placeKept<Row, Its extends LaidOut<Row>>(
  { laidFrom, movedDown, foundAgain }: Drawing<Row, Its>,
  paused: (isPaused: boolean) => void,
): PlaceKept<Row, Its> {
  const places: Record<Shown, Keeps<Its>> = { "the start-up": "the newest", "the conversation": "the newest" };
  let shown: Shown = "the start-up";
  const keeps = (place: Keeps<Its>) => {
    places[shown] = place;
    paused(shown === "the conversation" && place !== "the newest");
  };
  const stillFrom = (laid: Its, { rows, end }: Moved<Its["rows"]>) => {
    const isInView = ([, { bottom }]: readonly [Row, { readonly bottom: number }]) => bottom > laid.from;
    const first = [...laid.rows].find(isInView);
    const was = first === undefined || rows.has(first[0]) ? laid : foundAgain(laid, rows);
    const remain = [...was.rows].filter(([row]) => rows.has(row));
    const nearest = remain.find(isInView) ?? remain.at(-1);
    const from = nearest === undefined ? laid.from : laid.from + movedDown(nearest[0], { was, rows });
    return Math.min(end, Math.max(0, from));
  };
  return {
    stillFrom,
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

const onceLeft = <Its>(place: Keeps<Its>): Keeps<Its> =>
  place !== "the newest" && place.isLeaving ? "the newest" : place;

const isBackAtTheEnd = (was: ReadersPlace<unknown>, left: number) => left < was.left && left <= AT_THE_END;
