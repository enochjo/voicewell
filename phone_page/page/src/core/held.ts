import type { Effect } from "./effect";
import { type Beginning, type StepTo, standing, type Taken, taken } from "./machine";
import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";

export interface WholePage {
  readonly place: Place;
  readonly signIn: SignInState;
}

const SEAL: unique symbol = Symbol("only core/ opens this");

export interface PageHeld {
  readonly [SEAL]: WholePage;
}

export interface PageStep {
  readonly page: PageHeld;
  readonly effects: readonly Effect[];
}

interface PageBegun {
  readonly place: Beginning<Place>;
  readonly signIn: Beginning<SignInState>;
}

export const sealedAtFirst = ({ place, signIn }: PageBegun): PageStep => together(taken(signIn), taken(place));

interface PageStepped {
  readonly place: StepTo<Place>;
  readonly signIn: StepTo<SignInState>;
}

export const sealed = ({ place, signIn }: PageStepped): PageStep => together(taken(signIn), taken(place));

const together = (signIn: Taken<SignInState>, place: Taken<Place>): PageStep => ({
  page: { [SEAL]: { place: place.to, signIn: signIn.to } },
  effects: [...signIn.effects, ...place.effects],
});

export function pageIn(held: PageHeld): WholePage {
  return held[SEAL];
}

export function placeIn<Kind extends Place["kind"]>(held: PageHeld, kind: Kind): PlaceOf<Kind> {
  return standing(pageIn(held).place, kind);
}
