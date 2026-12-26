export type Look = "opacity" | "transform" | "backgroundColor";

export interface Timed {
  readonly plays: (element: HTMLElement, keyframes: readonly Keyframe[], times: number) => Animation;
}

export const lookOf = (element: HTMLElement, look: Look): string => getComputedStyle(element)[look];
