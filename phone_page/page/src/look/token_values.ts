export const MS_PER_SECOND = 1000;

export function tokenNumber(name: string): number {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const number = Number.parseFloat(value);
  if (Number.isNaN(number)) {
    throw new Error(`${name} holds no number: "${value}"`);
  }
  return value.endsWith("ms") ? number / MS_PER_SECOND : number;
}

export type MotionToken =
  | "--motion-fold"
  | "--motion-slide"
  | "--motion-naming"
  | "--motion-chosen"
  | "--motion-turn"
  | "--motion-give-way"
  | "--motion-overlap"
  | "--motion-take-over"
  | "--motion-fill"
  | "--motion-grow"
  | "--motion-grown-enough"
  | "--motion-grow-in"
  | "--motion-rise"
  | "--motion-prepared"
  | "--motion-unroll"
  | "--motion-over"
  | "--motion-glide"
  | "--motion-cue"
  | "--motion-wait"
  | "--motion-go"
  | "--motion-fade-in"
  | "--motion-nears"
  | "--motion-dashes-wait"
  | "--motion-dashes-even"
  | "--motion-typing-letter"
  | "--motion-typing-catch-up";

export const motionTime = (lasts: MotionToken | number) =>
  (typeof lasts === "number" ? lasts : tokenNumber(lasts)) * tokenNumber("--moves");
