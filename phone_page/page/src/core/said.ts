import type { Bubble, LanguagesChanged, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";

export interface ConversationPart {
  readonly bubbles: readonly Bubble[];
  readonly saidBy: ReadonlyMap<TurnId, VoiceNumber | null>;
  readonly names: ReadonlyMap<VoiceNumber, string>;
  readonly notes: readonly Note[];
  readonly naming: Naming | null;
  readonly caughtUp: boolean;
  readonly justCorrected: ReadonlyMap<TurnId, number>;
  readonly originalsShown: ReadonlySet<TurnId>;
}

export interface Note {
  readonly id: number;
  readonly after: number;
  readonly told: LanguagesChanged | Extract<ToPhone, { readonly kind: "voices_not_read" }>;
}

export interface Naming {
  readonly bubble: TurnId;
  readonly remember: boolean;
}

export const nothingSaid: ConversationPart = {
  bubbles: [],
  saidBy: new Map<TurnId, VoiceNumber | null>(),
  names: new Map<VoiceNumber, string>(),
  notes: [],
  naming: null,
  caughtUp: false,
  justCorrected: new Map<TurnId, number>(),
  originalsShown: new Set<TurnId>(),
};
