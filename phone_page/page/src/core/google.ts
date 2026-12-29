import { type Beginning, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

type GoogleStands = { readonly kind: "offered" } | { readonly kind: "failed" };

interface GoogleLeadsTo {
  readonly offered: "failed";
  readonly failed: "offered";
}

export type GoogleButton = StateOf<GoogleStands>;

type GoogleButtonAt<Kind extends GoogleButton["kind"]> = Extract<GoogleButton, { readonly kind: Kind }>;

type LeadsGoogleTo<Kind extends GoogleButton["kind"]> = GoogleButtonAt<Into<GoogleLeadsTo, Kind>>;

const { begins, goes } = machine<GoogleStands, GoogleLeadsTo, "offered">(null);

export const googleOffered: Beginning<GoogleButtonAt<"offered">> = begins({ kind: "offered" }, []);

export function googleFailed(was: GoogleButton): StepTo<GoogleButtonAt<"failed">> {
  switch (was.kind) {
    case "offered":
      return goes(was, { kind: "failed" }, []);
    case "failed":
      return stays(was, []);
  }
}

export const googleOfferedAgain = (was: LeadsGoogleTo<"offered">): StepTo<GoogleButtonAt<"offered">> =>
  goes(was, { kind: "offered" }, []);
