// All the browser keeps for the page, and the one way the page changes it.
import type { Group } from "../world/front_desk_asks";

/** @public What the browser keeps, each null for none. */
export interface Kept {
  // The mark of the sign-in.
  readonly signIn: string | null;
  // The key that gets this Phone back into the session it is starting or in, until that is known to be over.
  readonly key: string | null;
  // What the last start was for, for Start to offer next time.
  readonly lastStart: { readonly group: Group; readonly speaks: string } | null;
}

const NOTHING_KEPT: Kept = { signIn: null, key: null, lastStart: null };

/** @public A change of what the browser keeps. All else stays as it is by then, as another tab may have changed it. */
export type KeepEffect =
  // Keep what `change` holds.
  | { readonly kind: "keep"; readonly change: Partial<Kept> }
  // Keep `key` no longer, as its session is over. The key of a start made since stays.
  | { readonly kind: "forget_key"; readonly key: string };

/** @public */
export function keeping(change: Partial<Kept>): KeepEffect {
  return { kind: "keep", change };
}

export function forgetting(key: string): KeepEffect {
  return { kind: "forget_key", key };
}

/** What the browser holds as `text`, null for nothing yet. */
export function readKept(text: string | null): Kept {
  return text === null ? NOTHING_KEPT : { ...NOTHING_KEPT, ...(JSON.parse(text) as Partial<Kept>) };
}

/** @public What the browser is to hold after `effect`, holding `text` until then. */
export function keptAfter(text: string | null, effect: KeepEffect): string {
  const kept = readKept(text);
  switch (effect.kind) {
    case "keep":
      return JSON.stringify({ ...kept, ...effect.change } satisfies Kept);
    case "forget_key":
      return JSON.stringify({ ...kept, key: kept.key === effect.key ? null : kept.key } satisfies Kept);
  }
}
