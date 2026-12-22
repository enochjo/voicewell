// The World: everything outside the Phone page that the page acts on and hears from: what it opens on, its clock, the
// pure piece's Effects carried out and their happenings told back, the menu's place kept, what the page shows, and
// Google's button.
import type { Clock } from "./clock";
import type {
  Effect,
  Happening,
  MenuPlace,
  Place,
  PopUpOpen,
  SignIn,
  SignInEffect,
  SignInHappening,
} from "./pure_piece";

/** Where a World tells what happened, each happening as the pure piece takes it. */
export interface Told {
  readonly happened: (happening: Happening) => void;
  readonly signInHappened: (happening: SignInHappening) => void;
}

/** What the page opens on: its whole address, the device's languages, most preferred first, what it kept, the
 * sign-ins signed out of that it is yet to know have ended among it, and what is open over it. */
export interface Opening {
  readonly address: string;
  readonly languages: readonly string[];
  readonly keptMark: string | null;
  readonly keptStart: string | null;
  readonly keptSignIn: string | null;
  readonly oldSignIns: readonly string[];
  readonly menuPlace: MenuPlace | null;
  readonly popUp: PopUpOpen;
}

/** @public What the pure piece says the page shows: the kind of its place, of its sign-in, and what is open. */
export interface Showing {
  readonly place: Place["kind"];
  readonly signIn: SignIn["kind"];
  readonly popUp: PopUpOpen;
}

/** @public
 * The outside world, as the Phone page meets it. What each Effect asks for comes back through the Told the World was
 * made with, as the Effect promises, and never before carryOut returns.
 */
export interface World {
  readonly opening: Opening;
  carryOut(effect: Effect | SignInEffect): void;
  /** Calls `draw` once the page, its first Effects carried out, has been told all it opens on: only then is it drawn. */
  opened(draw: () => void): void;
  keepMenuPlace(place: MenuPlace): void;
  /** Told what the page shows each time it is drawn anew. */
  shows(showing: Showing): void;
  /** The clock everything on the page waits on and moves by. */
  readonly clock: Clock;
  /** Shows Google's own sign-in button for the client `clientId` in `parent`, until the function it gives is called. */
  showGoogleButton(parent: HTMLElement, clientId: string): () => void;
}

/** @public Makes a World that tells what happens to `told`. */
export type MakeWorld = (told: Told) => World;
