import type { AskEffect } from "./front_desk";
import { type Beginning, type Into, machine, type StateOf, type StepTo } from "./machine";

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

export type MembershipAt<Kind extends Membership["kind"]> = Extract<Membership, { readonly kind: Kind }>;

type LeadsOfferTo<Kind extends Membership["kind"]> = MembershipAt<Into<OfferLeadsTo, Kind>>;

const { begins, goes } = machine<OfferStands, OfferLeadsTo, "offered">(null);

export const membershipOffered: Beginning<MembershipAt<"offered">> = begins({ kind: "offered" }, []);

export const membershipAsked = (was: LeadsOfferTo<"asking">, ask: AskEffect): StepTo<MembershipAt<"asking">> =>
  goes(was, { kind: "asking" }, [ask]);

export const membershipOfferedAgain = (was: LeadsOfferTo<"offered">): StepTo<MembershipAt<"offered">> =>
  goes(was, { kind: "offered" }, []);

export const membershipRefused = (was: LeadsOfferTo<"refused">, why: string): StepTo<MembershipAt<"refused">> =>
  goes(was, { kind: "refused", why }, []);

export const membershipGiven = (was: LeadsOfferTo<"member">, group: string): StepTo<MembershipAt<"member">> =>
  goes(was, { kind: "member", group }, []);
