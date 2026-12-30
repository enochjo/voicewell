const JITTER = 4;
const AT_THE_END = 20;

type Keeps = "at the newest" | "on its way to the newest" | "the reader's place";

interface Scrolled {
  readonly by: number;
  readonly left: number;
}

export interface PlaceKept {
  readonly isTheNewest: () => boolean;
  readonly begins: (conversing: boolean) => boolean;
  readonly scrolled: (scrolled: Scrolled) => void;
  readonly latestAsked: () => void;
  readonly rested: () => void;
}

export function placeKept(conversingAtFirst: boolean, paused: (isPaused: boolean) => void): PlaceKept {
  let keeps: Keeps = "at the newest";
  let conversing = conversingAtFirst;
  const nowKeeps = (now: Keeps) => {
    keeps = now;
    paused(conversing && now === "the reader's place");
  };
  return {
    isTheNewest: () => keeps === "at the newest",
    begins: (now) => {
      const begins = now && !conversing;
      conversing = now;
      nowKeeps(begins ? "at the newest" : keeps);
      return begins;
    },
    scrolled: (scrolled) => nowKeeps(afterScroll(keeps, scrolled)),
    latestAsked: () => nowKeeps("on its way to the newest"),
    rested: () => nowKeeps(keeps === "on its way to the newest" ? "at the newest" : keeps),
  };
}

function afterScroll(keeps: Keeps, { by, left }: Scrolled): Keeps {
  if (by < 0) {
    return keeps === "at the newest" && left <= JITTER ? keeps : "the reader's place";
  }
  return left <= AT_THE_END ? "at the newest" : keeps;
}
