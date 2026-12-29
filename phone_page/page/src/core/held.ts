import type { Effect } from "./effect";
import { type Beginning, type StepTo, standing, type Taken, taken } from "./machine";
import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";

export interface WholePage {
  readonly place: Place;
  readonly signIn: SignInState;
}

const SEAL: unique symbol = Symbol("only core/ opens this");

const TO_DO: unique symbol = Symbol("only core/held.ts opens this");

export interface PageHeld {
  readonly [SEAL]: WholePage;
}

export interface PageStep {
  readonly page: PageHeld;
  readonly [TO_DO]: readonly Effect[];
}

interface PageBegun {
  readonly place: Beginning<Place>;
  readonly signIn: Beginning<SignInState>;
}

export const pageBegun = ({ place, signIn }: PageBegun): PageStep => together(taken(signIn), taken(place), []);

interface PageStepped {
  readonly place: StepTo<Place>;
  readonly signIn: StepTo<SignInState>;
}

type Facts = Readonly<Record<string, string | number | boolean | null>>;

interface TwoMoves<Noted extends Facts> {
  readonly notes: (page: WholePage) => Noted;
  readonly first: (page: WholePage) => PageStepped;
  readonly next: (page: WholePage, before: Noted) => PageStepped;
}

export function pageMoved<Noted extends Facts>(held: PageHeld, { notes, first, next }: TwoMoves<Noted>): PageStep {
  const was = held[SEAL];
  const once = first(was);
  const [signIn, place] = [taken(once.signIn), taken(once.place)];
  const settled = next({ signIn: signIn.to, place: place.to }, notes(was));
  return together(taken(settled.signIn), taken(settled.place), [...signIn.effects, ...place.effects]);
}

const together = (signIn: Taken<SignInState>, place: Taken<Place>, before: readonly Effect[]): PageStep => ({
  page: { [SEAL]: { place: place.to, signIn: signIn.to } },
  [TO_DO]: [...before, ...signIn.effects, ...place.effects],
});

export function eachToDo(step: PageStep, carryOut: (effect: Effect) => void): void {
  for (const effect of step[TO_DO]) {
    carryOut(effect);
  }
}

export function pageIn(held: PageHeld): WholePage {
  return held[SEAL];
}

export function placeIn<Kind extends Place["kind"]>(held: PageHeld, kind: Kind): PlaceOf<Kind> {
  return standing(pageIn(held).place, kind);
}
