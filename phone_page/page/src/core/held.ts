import { standing } from "./machine";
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

export function sealed(page: WholePage): PageHeld {
  return { [SEAL]: page };
}

export function pageIn(held: PageHeld): WholePage {
  return held[SEAL];
}

export function placeIn<Kind extends Place["kind"]>(held: PageHeld, kind: Kind): PlaceOf<Kind> {
  return standing(pageIn(held).place, kind);
}
