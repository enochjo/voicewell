import { type Group, type PageKey, records, type SignInMark } from "../wire/front_desk_asks";
import { fieldsOf, oneOf } from "../wire/read";
import { pageKeyIn, signInMarkIn } from "./front_desk";

export interface Kept {
  readonly signIn: SignInMark | null;
  readonly key: PageKey | null;
  readonly lastStart: { readonly group: Group; readonly speaks: string } | null;
}

const NOTHING_KEPT: Kept = { signIn: null, key: null, lastStart: null };

export type KeepEffect =
  | { readonly kind: "keep"; readonly change: Partial<Kept> }
  | { readonly kind: "forget_key"; readonly key: PageKey };

export function keeping(change: Partial<Kept>): KeepEffect {
  return { kind: "keep", change };
}

export function forgetting(key: PageKey): KeepEffect {
  return { kind: "forget_key", key };
}

const aGroup = oneOf<Group>(records, ["group"]);

export function readKept(text: string | null): Kept {
  if (text === null) {
    return NOTHING_KEPT;
  }
  const { signIn, key, lastStart } = fieldsOf(JSON.parse(text));
  const { group, speaks } = fieldsOf(lastStart);
  return {
    signIn: signInMarkIn(signIn),
    key: pageKeyIn(key),
    lastStart: aGroup.is(group) && typeof speaks === "string" ? { group, speaks } : null,
  };
}

export function keptAfter(text: string | null, effect: KeepEffect): string {
  const kept = readKept(text);
  switch (effect.kind) {
    case "keep":
      return JSON.stringify({ ...kept, ...effect.change } satisfies Kept);
    case "forget_key":
      return JSON.stringify({ ...kept, key: kept.key === effect.key ? null : kept.key } satisfies Kept);
  }
}
