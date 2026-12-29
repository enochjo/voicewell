import type { BecameAMember, MembershipRefused } from "../wire/front_desk_asks";
import { type Asked, asking } from "./front_desk";
import { type AsksFor, type Beginning, machine, type StateOf, type StepTo } from "./machine";

type OfferStands =
  | { readonly kind: "hosting" }
  | { readonly kind: "offered" }
  | { readonly kind: "asking" }
  | { readonly kind: "refused"; readonly told: MembershipRefused }
  | { readonly kind: "unreached" }
  | { readonly kind: "member"; readonly told: BecameAMember };

interface OfferLeadsTo {
  readonly hosting: never;
  readonly offered: "asking";
  readonly asking: "offered" | "refused" | "unreached" | "member";
  readonly refused: "asking";
  readonly unreached: "asking";
  readonly member: never;
}

interface OfferHolds {
  readonly asking: AsksFor<"become_a_member">;
}

export type Membership = StateOf<OfferStands, OfferLeadsTo, OfferHolds>;

export type MembershipAt<Kind extends Membership["kind"]> = Extract<Membership, { readonly kind: Kind }>;

const { begins, goes } = machine<OfferStands, OfferLeadsTo, "offered" | "hosting", OfferHolds>(null);

export const membershipOffered: Beginning<MembershipAt<"offered">> = begins({ kind: "offered" }, []);

export const membershipOfHost: Beginning<MembershipAt<"hosting">> = begins({ kind: "hosting" }, []);

export const membershipAsked = (
  was: MembershipAt<"offered" | "refused" | "unreached">,
  join: Asked<"become_a_member">,
): StepTo<MembershipAt<"asking">> => goes(was, { kind: "asking" }, [asking(join)]);

export const membershipOfferedAgain = (was: MembershipAt<"asking">): StepTo<MembershipAt<"offered">> =>
  goes(was, { kind: "offered" }, []);

export const membershipRefused = (
  was: MembershipAt<"asking">,
  told: MembershipRefused,
): StepTo<MembershipAt<"refused">> => goes(was, { kind: "refused", told }, []);

export const membershipUnreached = (was: MembershipAt<"asking">): StepTo<MembershipAt<"unreached">> =>
  goes(was, { kind: "unreached" }, []);

export const membershipGiven = (was: MembershipAt<"asking">, told: BecameAMember): StepTo<MembershipAt<"member">> =>
  goes(was, { kind: "member", told }, []);
