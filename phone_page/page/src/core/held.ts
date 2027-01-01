import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";

export interface WholePage {
  readonly address: string;
  readonly place: Place;
  readonly signIn: SignInState;
}

const SEAL: unique symbol = Symbol("only core/ opens this");

export interface PageHeld {
  readonly [SEAL]: WholePage;
}

export function sealed(page: WholePage): PageHeld {
  return { [SEAL]: page };
}

export function pageIn(held: PageHeld): WholePage {
  return held[SEAL];
}

export function placeIn<Kind extends Place["kind"]>(held: PageHeld, kind: Kind): PlaceOf<Kind> {
  const { place } = pageIn(held);
  if (!isAt(place, kind)) {
    throw new Error(`The page was asked what ${kind} shows while showing ${place.kind}`);
  }
  return place;
}

function isAt<Kind extends Place["kind"]>(place: Place, kind: Kind): place is PlaceOf<Kind> {
  return place.kind === kind;
}
