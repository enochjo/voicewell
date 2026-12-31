import { asks, type Group, type SignInMark, type SpeechModels } from "../wire/front_desk_asks";
import type { SessionKey } from "../wire/keys";
import { fieldsOf, isOne, named, oneOf, readFields } from "../wire/read";
import type { LanguageCode } from "../wire/session_messages";
import { isReadable } from "./readable";

export interface Kept {
  readonly signIn: SignInMark | null;
  readonly key: SessionKey | null;
  readonly lastStart: {
    readonly group: Group;
    readonly speaks: LanguageCode | null;
    readonly speechModels: SpeechModels | null;
  } | null;
}

const NOTHING_KEPT: Kept = { signIn: null, key: null, lastStart: null };

export type KeepEffect =
  | { readonly kind: "keep"; readonly change: Partial<Kept> }
  | { readonly kind: "forget_key"; readonly key: SessionKey };

export function keeping(change: Partial<Kept>): KeepEffect {
  return { kind: "keep", change };
}

export function forgetting(key: SessionKey): KeepEffect {
  return { kind: "forget_key", key };
}

const aGroup = oneOf<Group>(asks.make_group.answers.records, ["group"]);
const someSpeechModels = oneOf<SpeechModels>(asks.start_session.asked.records, ["speech_models"]);

export function readKept(text: string | null): Kept {
  if (text === null) {
    return NOTHING_KEPT;
  }
  const { signIn, key, lastStart } = readFields(text);
  const { group, speaks, speechModels } = fieldsOf(lastStart);
  return {
    signIn: typeof signIn === "string" ? named<SignInMark>(signIn) : null,
    key: typeof key === "string" ? named<SessionKey>(key) : null,
    lastStart: isOne(group, aGroup)
      ? {
          group,
          speaks: isReadable(speaks) ? speaks : null,
          speechModels: isOne(speechModels, someSpeechModels) ? speechModels : null,
        }
      : null,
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
