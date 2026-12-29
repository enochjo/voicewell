import { type Beginning, begun, standing } from "./machine";
import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";
import type { Stepped } from "./step";

export interface WholePage {
  readonly place: Place;
  readonly signIn: SignInState;
}

const SEAL: unique symbol = Symbol("only core/ opens this");

export interface PageHeld {
  readonly [SEAL]: WholePage;
}

interface PageBegun {
  readonly place: Beginning<Place>;
  readonly signIn: Beginning<SignInState>;
}

export function sealedAtFirst({ place, signIn }: PageBegun): PageHeld {
  return { [SEAL]: { place: begun(place), signIn: begun(signIn) } };
}

interface PageStepped {
  readonly place: Stepped<Place>;
  readonly signIn: Stepped<SignInState>;
}

export function sealed({ place, signIn }: PageStepped): PageHeld {
  return { [SEAL]: { place: place.to, signIn: signIn.to } };
}

export function pageIn(held: PageHeld): WholePage {
  return held[SEAL];
}

export function placeIn<Kind extends Place["kind"]>(held: PageHeld, kind: Kind): PlaceOf<Kind> {
  return standing(pageIn(held).place, kind);
}
