import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type InvitedStands = { readonly kind: "asked" } | { readonly kind: "choosing_language" } | { readonly kind: "settled" };

interface InvitedLeadsTo {
  readonly asked: "choosing_language" | "settled";
  readonly choosing_language: "asked" | "settled";
  readonly settled: never;
}

export type Invited = StateOf<InvitedStands, InvitedLeadsTo>;

export type InvitedAt<Kind extends Invited["kind"]> = Extract<Invited, { readonly kind: Kind }>;

const { begins, goes } = machine<InvitedStands, InvitedLeadsTo, "asked" | "settled">(null);

export const invitedFirst: Beginning<InvitedAt<"asked">> = begins({ kind: "asked" }, []);

export const notInvited: Beginning<InvitedAt<"settled">> = begins({ kind: "settled" }, []);

export function invitedLanguagesTapped(was: InvitedAt<"asked" | "choosing_language">): StepTo<Invited> {
  switch (was.kind) {
    case "asked":
      return goes(was, { kind: "choosing_language" }, []);
    case "choosing_language":
      return goes(was, { kind: "asked" }, []);
  }
}

export function invitedLanguageChosen(was: Invited): StepTo<Invited> {
  switch (was.kind) {
    case "asked":
    case "settled":
      return stays(was, []);
    case "choosing_language":
      return goes(was, { kind: "asked" }, []);
  }
}

export function invitedAnswered(was: Invited): StepTo<InvitedAt<"settled">> {
  switch (was.kind) {
    case "asked":
    case "choosing_language":
      return goes(was, { kind: "settled" }, []);
    case "settled":
      return stays(was, []);
  }
}

export function isInvited({ kind }: Invited): boolean {
  switch (kind) {
    case "asked":
    case "choosing_language":
      return true;
    case "settled":
      return false;
  }
}

export function isChoosing({ kind }: Invited): boolean {
  switch (kind) {
    case "asked":
    case "settled":
      return false;
    case "choosing_language":
      return true;
  }
}
