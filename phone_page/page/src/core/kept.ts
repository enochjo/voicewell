import { asks, type Group } from "../world/front_desk_asks";
import { fieldsOf, isOne, oneOf } from "../world/read";

export interface Kept {
  readonly signIn: string | null;
  readonly key: string | null;
  readonly lastStart: { readonly group: Group; readonly speaks: string } | null;
}

const NOTHING_KEPT: Kept = { signIn: null, key: null, lastStart: null };

export type KeepEffect =
  | { readonly kind: "keep"; readonly change: Partial<Kept> }
  | { readonly kind: "forget_key"; readonly key: string };

export function keeping(change: Partial<Kept>): KeepEffect {
  return { kind: "keep", change };
}

export function forgetting(key: string): KeepEffect {
  return { kind: "forget_key", key };
}

const aGroup = oneOf<Group>(asks.make_group.answers.records, ["group"]);

export function readKept(text: string | null): Kept {
  if (text === null) {
    return NOTHING_KEPT;
  }
  const { signIn, key, lastStart } = fieldsOf(JSON.parse(text));
  const { group, speaks } = fieldsOf(lastStart);
  return {
    signIn: textIn(signIn),
    key: textIn(key),
    lastStart: isOne(group, aGroup) && typeof speaks === "string" ? { group, speaks } : null,
  };
}

const textIn = (field: unknown) => (typeof field === "string" ? field : null);

export function keptAfter(text: string | null, effect: KeepEffect): string {
  const kept = readKept(text);
  switch (effect.kind) {
    case "keep":
      return JSON.stringify({ ...kept, ...effect.change } satisfies Kept);
    case "forget_key":
      return JSON.stringify({ ...kept, key: kept.key === effect.key ? null : kept.key } satisfies Kept);
  }
}
