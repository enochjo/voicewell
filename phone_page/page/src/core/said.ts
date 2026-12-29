import type { MadeName } from "../wire/front_desk_asks";
import type { Bubble, LanguagesChanged, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

interface Said {
  readonly bubbles: readonly Bubble[];
  readonly saidBy: ReadonlyMap<TurnId, VoiceNumber | null>;
  readonly names: ReadonlyMap<VoiceNumber, MadeName>;
  readonly notes: readonly Note[];
  readonly justCorrected: ReadonlyMap<TurnId, number>;
  readonly originalsShown: ReadonlySet<TurnId>;
}

export interface Note {
  readonly id: number;
  readonly after: TurnId | null;
  readonly told: LanguagesChanged | Extract<ToPhone, { readonly kind: "voices_not_read" }>;
}

interface CatchingUp extends Said {
  readonly kind: "catching_up";
}

interface OnceCaughtUp extends Said {
  readonly kind: "caught_up";
}

interface SaidLeadsTo {
  readonly catching_up: "caught_up";
  readonly caught_up: never;
}

export type ConversationPart = StateOf<CatchingUp | OnceCaughtUp, SaidLeadsTo>;

type ConversationAt<Kind extends ConversationPart["kind"]> = Extract<ConversationPart, { readonly kind: Kind }>;

const { begins, goes } = machine<CatchingUp | OnceCaughtUp, SaidLeadsTo, "catching_up">(null);

export const nothingSaid: Beginning<ConversationAt<"catching_up">> = begins(
  {
    kind: "catching_up",
    bubbles: [],
    saidBy: new Map<TurnId, VoiceNumber | null>(),
    names: new Map<VoiceNumber, MadeName>(),
    notes: [],
    justCorrected: new Map<TurnId, number>(),
    originalsShown: new Set<TurnId>(),
  },
  [],
);

export function conversationCaughtUp(was: ConversationPart): StepTo<ConversationAt<"caught_up">> {
  switch (was.kind) {
    case "catching_up": {
      const { bubbles, saidBy, names, notes, justCorrected, originalsShown } = was;
      return goes(was, { kind: "caught_up", bubbles, saidBy, names, notes, justCorrected, originalsShown }, []);
    }
    case "caught_up":
      return stays(was, []);
  }
}

export function onceCaughtUp(conversation: ConversationPart): ConversationPart | null {
  switch (conversation.kind) {
    case "catching_up":
      return null;
    case "caught_up":
      return conversation;
  }
}
