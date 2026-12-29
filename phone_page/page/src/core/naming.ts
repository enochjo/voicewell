import type { TurnId } from "../wire/session_messages";
import { type Beginning, changes, machine, type StateOf, type StepTo, stays } from "./machine";

type NamingStands =
  | { readonly kind: "shut" }
  | { readonly kind: "for_now"; readonly bubble: TurnId }
  | { readonly kind: "for_good"; readonly bubble: TurnId };

interface NamingLeadsTo {
  readonly shut: "for_now";
  readonly for_now: "for_good" | "shut";
  readonly for_good: "for_now" | "shut";
}

export type Naming = StateOf<NamingStands, NamingLeadsTo>;

type NamingAt<Kind extends Naming["kind"]> = Extract<Naming, { readonly kind: Kind }>;

const { begins, goes } = machine<NamingStands, NamingLeadsTo, "shut">(null);

export const namingShutAtFirst: Beginning<NamingAt<"shut">> = begins({ kind: "shut" }, []);

export function namingOpened(was: Naming, bubble: TurnId): StepTo<NamingAt<"for_now">> {
  switch (was.kind) {
    case "shut":
    case "for_good":
      return goes(was, { kind: "for_now", bubble }, []);
    case "for_now":
      return changes(was, { bubble }, []);
  }
}

export function namingShut(was: Naming): StepTo<NamingAt<"shut">> {
  switch (was.kind) {
    case "for_now":
    case "for_good":
      return goes(was, { kind: "shut" }, []);
    case "shut":
      return stays(was, []);
  }
}

export function rememberTapped(was: Naming): StepTo<Naming> {
  switch (was.kind) {
    case "for_now":
      return goes(was, { kind: "for_good", bubble: was.bubble }, []);
    case "for_good":
      return goes(was, { kind: "for_now", bubble: was.bubble }, []);
    case "shut":
      return stays(was, []);
  }
}

export const namingWithout = (was: Naming, gone: TurnId): StepTo<Naming> =>
  cardIn(was)?.bubble === gone ? namingShut(was) : stays(was, []);

export interface NamingCard {
  readonly bubble: TurnId;
  readonly remember: boolean;
}

export function cardIn(naming: Naming): NamingCard | null {
  switch (naming.kind) {
    case "shut":
      return null;
    case "for_now":
      return { bubble: naming.bubble, remember: false };
    case "for_good":
      return { bubble: naming.bubble, remember: true };
  }
}
