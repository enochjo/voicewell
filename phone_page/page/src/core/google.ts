import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type GoogleStands = { readonly kind: "offered" } | { readonly kind: "failed" };

interface GoogleLeadsTo {
  readonly offered: "failed";
  readonly failed: "offered";
}

export type GoogleButton = StateOf<GoogleStands, GoogleLeadsTo>;

type GoogleButtonAt<Kind extends GoogleButton["kind"]> = Extract<GoogleButton, { readonly kind: Kind }>;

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

export const googleOfferedAgain = (was: GoogleButtonAt<"failed">): StepTo<GoogleButtonAt<"offered">> =>
  goes(was, { kind: "offered" }, []);
