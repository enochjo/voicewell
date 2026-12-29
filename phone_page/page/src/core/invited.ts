import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type InvitedStands = { readonly kind: "asked" } | { readonly kind: "choosing_language" };

interface InvitedLeadsTo {
  readonly asked: "choosing_language";
  readonly choosing_language: "asked";
}

export type Invited = StateOf<InvitedStands>;

type InvitedAt<Kind extends Invited["kind"]> = Extract<Invited, { readonly kind: Kind }>;

const { begins, goes } = machine<InvitedStands, InvitedLeadsTo, "asked">(null);

export const invitedFirst: Beginning<InvitedAt<"asked">> = begins({ kind: "asked" }, []);

export function invitedLanguagesTapped(was: Invited): StepTo<Invited> {
  switch (was.kind) {
    case "asked":
      return goes(was, { kind: "choosing_language" }, []);
    case "choosing_language":
      return goes(was, { kind: "asked" }, []);
  }
}

export function invitedLanguageChosen(was: Invited): StepTo<InvitedAt<"asked">> {
  switch (was.kind) {
    case "asked":
      return stays(was, []);
    case "choosing_language":
      return goes(was, { kind: "asked" }, []);
  }
}

export function isChoosing({ kind }: Invited): boolean {
  switch (kind) {
    case "asked":
      return false;
    case "choosing_language":
      return true;
  }
}
