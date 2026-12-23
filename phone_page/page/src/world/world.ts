// The World: everything outside the Phone page that it acts on and hears from.

import type { Effect } from "../pure_piece/step";
import type { Happening, PageOpening } from "../pure_piece/whole_page";
import type { Clock } from "./clock";

/** @public The outside world, as the Phone page meets it. */
export interface World {
  readonly opening: PageOpening;
  /** What comes back is told as a happening, never before this returns. */
  carryOut(effect: Effect): void;
  /** Calls `draw` once the page has been told all it opens on: only then is it drawn. */
  opened(draw: () => void): void;
  /** A mark for one start, which no other has and nobody can guess. */
  newMark(): string;
  readonly clock: Clock;
  /** Shows Google's own sign-in button for the client `clientId` in `parent`, until the function it gives is called. */
  showGoogleButton(parent: HTMLElement, clientId: string): () => void;
}

/** Tells the page that something happened. */
export type Happened = (happening: Happening) => void;

/** @public Makes a World that tells what happens by `happened`. */
export type MakeWorld = (happened: Happened) => World;
