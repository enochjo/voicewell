import { type Into, machine, type StateOf } from "./machine";

type OfferStands =
  | { readonly kind: "offered" }
  | { readonly kind: "asking" }
  | { readonly kind: "refused"; readonly why: string }
  | { readonly kind: "member"; readonly group: string };

interface OfferLeadsTo {
  readonly offered: "asking";
  readonly asking: "offered" | "refused" | "member";
  readonly refused: "asking";
  readonly member: never;
}

export type Membership = StateOf<OfferStands>;

type LeadsOfferTo<Kind extends Membership["kind"]> = Extract<Membership, { readonly kind: Into<OfferLeadsTo, Kind> }>;

const { begins, goes } = machine<OfferStands, OfferLeadsTo, "offered">();

export const membershipOffered: Membership = begins({ kind: "offered" });

export const membershipAsked = (was: LeadsOfferTo<"asking">): Membership => goes(was, { kind: "asking" });

export const membershipOfferedAgain = (was: LeadsOfferTo<"offered">): Membership => goes(was, { kind: "offered" });

export const membershipRefused = (was: LeadsOfferTo<"refused">, why: string): Membership =>
  goes(was, { kind: "refused", why });

export const membershipGiven = (was: LeadsOfferTo<"member">, group: string): Membership =>
  goes(was, { kind: "member", group });
