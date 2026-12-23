// The value of a token of tokens.css as a number, for code that works things out from it.

/** @public Milliseconds in a second, as the browser's clocks and timers count. */
export const MS_PER_SECOND = 1000;

/** The token `name` as it applies to the page now, as a number: a timing in seconds, a length in CSS pixels. */
export function tokenNumber(name: string): number {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const number = Number.parseFloat(value) || 0;
  return value.endsWith("ms") ? number / MS_PER_SECOND : number;
}

/** A motion token of tokens.css, by name. */
export type MotionToken =
  | "--motion-fold"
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
  | "--motion-typing-letter"
  | "--motion-typing-catch-up";

/** How long the motion token `name` lasts, in seconds. It is 0 with the phone's Reduce motion setting on. */
export const motionTime = (name: MotionToken) => tokenNumber(name) * tokenNumber("--moves");
