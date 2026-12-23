// What a rule about how a Screen is laid out is.

import type { Page } from "playwright";
import type { StressState } from "./stress_states";

// Every fault it finds with the Screen open on `page` in `state`, standing still, each in words. It leaves the page
// scrolled as it was.
export type Rule = (page: Page, state: StressState) => Promise<readonly string[]>;

// How far, in CSS pixels, something may seem to cross a line only because the page's sizes are fractions.
export const ROUNDING = 0.1;

// `fault` with its measure where that is over `most`, else nothing.
export const over = (measured: number, most: number, fault: string): readonly string[] =>
  measured > most ? [`${fault}, by ${measured.toFixed(1)}`] : [];
