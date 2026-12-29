import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type MenuStands = { readonly kind: "in" } | { readonly kind: "out" };

interface MenuLeadsTo {
  readonly in: "out";
  readonly out: "in";
}

export type MenuOut = StateOf<MenuStands, MenuLeadsTo>;

type MenuAt<Kind extends MenuOut["kind"]> = Extract<MenuOut, { readonly kind: Kind }>;

const { begins, goes } = machine<MenuStands, MenuLeadsTo, "in">(null);

export const menuInAtFirst: Beginning<MenuAt<"in">> = begins({ kind: "in" }, []);

export function menuPulledOut(was: MenuOut): StepTo<MenuAt<"out">> {
  switch (was.kind) {
    case "in":
      return goes(was, { kind: "out" }, []);
    case "out":
      return stays(was, []);
  }
}

export function menuPutIn(was: MenuOut): StepTo<MenuAt<"in">> {
  switch (was.kind) {
    case "out":
      return goes(was, { kind: "in" }, []);
    case "in":
      return stays(was, []);
  }
}

export function isOut({ kind }: MenuOut): boolean {
  switch (kind) {
    case "out":
      return true;
    case "in":
      return false;
  }
}
