import type { AccountShown, Group } from "../wire/front_desk_asks";
import { type Beginning, changes, machine, type StateOf, type StepTo, stays } from "./machine";

type PickedStands = { readonly kind: "none" } | { readonly kind: "picked"; readonly group: Group };

interface PickedLeadsTo {
  readonly none: "picked";
  readonly picked: "none";
}

export type GroupPicked = StateOf<PickedStands, PickedLeadsTo>;

type PickedAt<Kind extends GroupPicked["kind"]> = Extract<GroupPicked, { readonly kind: Kind }>;

const { begins, goes } = machine<PickedStands, PickedLeadsTo, GroupPicked["kind"]>(null);

export const groupAtFirst = (group: Group | null): Beginning<GroupPicked> =>
  group === null ? begins({ kind: "none" }, []) : begins({ kind: "picked", group }, []);

export function groupTapped(was: GroupPicked, group: Group): StepTo<PickedAt<"picked">> {
  switch (was.kind) {
    case "none":
      return goes(was, { kind: "picked", group }, []);
    case "picked":
      return changes(was, { group }, []);
  }
}

export function noGroup(was: GroupPicked): StepTo<PickedAt<"none">> {
  switch (was.kind) {
    case "none":
      return stays(was, []);
    case "picked":
      return goes(was, { kind: "none" }, []);
  }
}

export function groupAmong(was: GroupPicked, { groups }: AccountShown): StepTo<GroupPicked> {
  const [first] = groups;
  const still = groups.find(({ id }) => id === groupIn(was)?.id) ?? first;
  return still === undefined ? noGroup(was) : groupTapped(was, still);
}

export function groupIn(picked: GroupPicked): Group | null {
  switch (picked.kind) {
    case "none":
      return null;
    case "picked":
      return picked.group;
  }
}
