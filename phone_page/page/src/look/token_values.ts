export const MS_PER_SECOND = 1000;

export function tokenNumber(name: string): number {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const number = Number.parseFloat(value) || 0;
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
  | "--motion-glow"
  | "--motion-fade-in"
  | "--motion-nears"
  | "--motion-dashes-wait"
  | "--motion-dashes-even"
  | "--motion-typing-letter"
  | "--motion-typing-catch-up";

export const motionTime = (name: MotionToken) => tokenNumber(name) * tokenNumber("--moves");
