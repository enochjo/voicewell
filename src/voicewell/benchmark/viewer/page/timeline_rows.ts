import { LANE_LOOK } from "./looks";

const RULER = 18;
export const ROW_GAP = 10;
const LEAST_ROW = 48;

const LOOKS = {
  said: {
    name: "Said",
    sub: "the Reference: who really spoke, and what became of each word",
    share: 0.26,
    colour: "#222",
  },
  shown: {
    name: "On the phone",
    sub: "each line when it appeared, under the voice it was given",
    share: 0.22,
    colour: "#222",
  },
  heard: { ...LANE_LOOK.Hearing, sub: "inside: the words as the hearing model wrote them", share: 0.17 },
  words: {
    name: "Words",
    sub: "inside: each spot's word shown, “–” for nothing",
    share: 0.14,
    colour: LANE_LOOK.Hearing.colour,
  },
  turnsGivenToVoices: {
    ...LANE_LOOK["Who said it"],
    sub: "inside: the voice each turn's Local speaker joined; drift, a turn that sounded like another voice",
    share: 0.21,
  },
};

export interface PlacedRow {
  readonly name: string;
  readonly sub: string;
  readonly colour: string;
  readonly top: number;
  readonly height: number;
}

export type PlacedRows = Readonly<Record<keyof typeof LOOKS, PlacedRow>>;

export function rowsWithin(height: number): PlacedRows {
  const usable = height - RULER - ROW_GAP * Object.keys(LOOKS).length;
  let below = RULER;
  const next = ({ share, ...look }: (typeof LOOKS)["said"]): PlacedRow => {
    const row = { ...look, top: below, height: Math.max(LEAST_ROW, Math.floor(usable * share)) };
    below += row.height + ROW_GAP;
    return row;
  };
  return {
    said: next(LOOKS.said),
    shown: next(LOOKS.shown),
    heard: next(LOOKS.heard),
    words: next(LOOKS.words),
    turnsGivenToVoices: next(LOOKS.turnsGivenToVoices),
  };
}
