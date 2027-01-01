import { describe, expect, test } from "vitest";
import { placeKept } from "./page/src/session/following/place_kept";

const ORDERS = 4000;
const LONGEST = 40;
const SCREEN = 800;
const MORE_THAN_A_JITTER = 30;
const ROUNDING = 0.001;

interface Row {
  readonly bubble: number;
  readonly high: number;
}

interface Laid {
  readonly from: number;
  readonly rows: ReadonlyMap<Row, { readonly top: number; readonly bottom: number }>;
}

const bubbleIn = (laid: Laid, bubble: number) => [...laid.rows].find(([row]) => row.bubble === bubble);

const DRAWING = {
  laidFrom: (from: number, rows: Laid["rows"]): Laid => ({ from, rows }),
  movedDown: (row: Row, { was, rows }: { readonly was: Laid; readonly rows: Laid["rows"] }) =>
    (rows.get(row)?.top ?? 0) - (was.rows.get(row)?.top ?? 0),
  foundAgain: (laid: Laid, rows: Laid["rows"]): Laid => ({
    ...laid,
    rows: new Map(
      [...laid.rows].map(([row, span]) => [[...rows.keys()].find(({ bubble }) => bubble === row.bubble) ?? row, span]),
    ),
  }),
};

class Reader {
  laid: Laid = { from: 0, rows: new Map() };
  #feed: readonly Row[] = [];
  #screen = SCREEN;
  #newest = 0;
  readonly #told = { isPaused: false };
  readonly #kept = placeKept<Row, Laid>(DRAWING, (isPaused) => {
    this.#told.isPaused = isPaused;
  });

  get isPaused(): boolean {
    return this.#told.isPaused;
  }

  get isAtTheEnd(): boolean {
    return !this.isPaused && this.laid.from === this.end;
  }

  get bubbles(): readonly number[] {
    return this.#feed.map(({ bubble }) => bubble);
  }

  get end(): number {
    return Math.max(0, this.#feed.reduce((high, row) => high + row.high, 0) - this.#screen);
  }

  get inView(): readonly number[] {
    return [...this.laid.rows]
      .filter(([, { top, bottom }]) => bottom > this.laid.from && top < this.laid.from + this.#screen)
      .map(([{ bubble }]) => bubble);
  }

  onScreenAt(bubble: number): number | null {
    const found = bubbleIn(this.laid, bubble);
    return found === undefined ? null : found[1].top - this.laid.from;
  }

  comes(high: number): void {
    this.#newest += 1;
    this.#shows([...this.#feed, { bubble: this.#newest, high }]);
  }

  becomes({ bubble, high }: Row): void {
    this.#redraws((row) => (row.bubble === bubble ? { bubble, high } : row));
  }

  goes(bubble: number): void {
    this.#shows(this.#feed.filter((row) => row.bubble !== bubble));
  }

  reconnects(without: number | null): void {
    this.#shows(this.#feed.filter(({ bubble }) => bubble !== without).map((row) => ({ ...row })));
  }

  turns(): void {
    this.#screen = this.#screen === SCREEN ? SCREEN / 2 : SCREEN;
    this.#settles();
  }

  swipes(by: number): void {
    const from = Math.min(this.end, Math.max(0, this.laid.from + by));
    const moved = from - this.laid.from;
    this.laid = { ...this.laid, from };
    if (moved !== 0) {
      this.#kept.readerScrolled({ laid: this.laid, by: moved, end: this.end });
    }
  }

  tapsLatest(): void {
    this.#kept.latestAsked();
  }

  rests(): void {
    this.#kept.rested();
    this.#settles();
  }

  #redraws(drawn: (row: Row) => Row): void {
    this.#shows(this.#feed.map(drawn));
  }

  #shows(feed: readonly Row[]): void {
    this.#feed = feed;
    this.#settles();
  }

  #settles(): void {
    let top = 0;
    const rows = new Map(
      this.#feed.map((row) => {
        const span = { top, bottom: top + row.high };
        top = span.bottom;
        return [row, span];
      }),
    );
    const from = this.#kept.settles({ conversing: true, rows, end: this.end });
    this.laid = { from, rows };
  }
}

type Roll = (sides: number) => number;

function dice(seed: number): Roll {
  let state = seed;
  return (sides) => {
    state = (state * 48_271 + 11) % 2_147_483_647;
    return Math.floor((state / 2_147_483_647) * sides);
  };
}

const someHeight = (roll: Roll) => 60 + 24 * roll(8);

interface Told {
  readonly name: string;
  readonly happens: (reader: Reader) => void;
}

function somethingTold(reader: Reader, roll: Roll): Told {
  const { bubbles } = reader;
  const one = bubbles[roll(bubbles.length)] ?? 0;
  const high = someHeight(roll);
  const may: readonly Told[] = [
    { name: `a Bubble ${high} high comes`, happens: (it) => it.comes(high) },
    { name: `Bubble ${one} becomes ${high} high`, happens: (it) => it.becomes({ bubble: one, high }) },
    { name: `Bubble ${one} is taken back`, happens: (it) => it.goes(one) },
    { name: "the newest is taken back", happens: (it) => it.goes(bubbles.at(-1) ?? 0) },
    { name: "the phone reconnects", happens: (it) => it.reconnects(null) },
    { name: `the phone reconnects without Bubble ${one}`, happens: (it) => it.reconnects(one) },
    { name: "the phone turns", happens: (it) => it.turns() },
  ];
  return may[roll(may.length)] ?? { name: "nothing", happens: () => undefined };
}

function playedFrom(seed: number): { readonly reader: Reader; readonly roll: Roll } {
  const [reader, roll] = [new Reader(), dice(seed)];
  for (let bubble = 0; bubble < 20; bubble++) {
    reader.comes(someHeight(roll));
  }
  return { reader, roll };
}

interface Happened {
  readonly happened: string;
  readonly wrong: string | null;
}

type Plays = (reader: Reader, roll: Roll) => Happened;

function firstWrong(plays: Plays): string | null {
  for (let seed = 0; seed < ORDERS; seed++) {
    const { reader, roll } = playedFrom(seed);
    const all = [`seed ${seed}`];
    for (let step = 0; step < LONGEST; step++) {
      const { happened, wrong } = plays(reader, roll);
      all.push(happened);
      if (wrong !== null) {
        return [...all, wrong].join("\n");
      }
    }
  }
  return null;
}

function scrollsUp(reader: Reader, roll: Roll): void {
  reader.swipes(-MORE_THAN_A_JITTER - roll(1200));
}

function movedOnScreen(reader: Reader, before: ReadonlyMap<number, number | null>): number {
  const first = [...before.keys()].find((bubble) => reader.bubbles.includes(bubble));
  const isAtAnEdge = reader.laid.from === 0 || reader.laid.from === reader.end;
  return first === undefined || isAtAnEdge ? 0 : (reader.onScreenAt(first) ?? 0) - (before.get(first) ?? 0);
}

function leavesTheEnd(reader: Reader, roll: Roll): Happened {
  scrollsUp(reader, roll);
  const isFollowed = !reader.isPaused && reader.end - reader.laid.from >= MORE_THAN_A_JITTER;
  return { happened: "the reader scrolls up", wrong: isFollowed ? "they are still followed" : null };
}

function readsOn(reader: Reader, told: Told): Happened {
  const before = new Map(reader.inView.map((bubble) => [bubble, reader.onScreenAt(bubble)]));
  told.happens(reader);
  const moved = movedOnScreen(reader, before);
  const isPulledBack = !(reader.isPaused || reader.isAtTheEnd);
  const isWrong = Math.abs(moved) > ROUNDING || isPulledBack;
  return { happened: told.name, wrong: isWrong ? `what they read moves ${moved}px` : null };
}

describe("Following the newest words, whatever order things happen in", () => {
  test("a reader at the end is kept at the end by all that is told", () => {
    const wrong = firstWrong((reader, roll) => {
      const told = somethingTold(reader, roll);
      told.happens(reader);
      return { happened: told.name, wrong: reader.isAtTheEnd ? null : "they are left behind" };
    });

    expect(wrong).toBeNull();
  });

  test("a reader who scrolled up keeps what they read where it is", () => {
    let held = 0;
    const wrong = firstWrong((reader, roll) => {
      if (!reader.isPaused) {
        return leavesTheEnd(reader, roll);
      }
      held += 1;
      return readsOn(reader, somethingTold(reader, roll));
    });

    expect(wrong).toBeNull();
    expect(held).toBeGreaterThan(ORDERS);
  });

  test.each<[string, (reader: Reader, roll: Roll) => void]>([
    ["scrolling back to the end", (reader) => reader.swipes(reader.end)],
    [
      "a tap on Latest, whatever comes on the way,",
      (reader, roll) => {
        reader.tapsLatest();
        somethingTold(reader, roll).happens(reader);
        reader.rests();
      },
    ],
  ])("%s follows again", (_name, goesBack) => {
    let wentBack = 0;
    const wrong = firstWrong((reader, roll) => {
      scrollsUp(reader, roll);
      const told = somethingTold(reader, roll);
      told.happens(reader);
      wentBack += reader.isPaused ? 1 : 0;
      goesBack(reader, roll);
      return {
        happened: `they scroll up, ${told.name}, they go back`,
        wrong: reader.isAtTheEnd ? null : "they aren't followed",
      };
    });

    expect(wrong).toBeNull();
    expect(wentBack).toBeGreaterThan(ORDERS);
  });
});
