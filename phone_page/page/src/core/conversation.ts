import type { Bubble, SaidBy, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import type { ConversationHappening } from "./happening";
import type { ConversationPart, Naming, Place, PlaceOf } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

export const nothingSaid: ConversationPart = {
  bubbles: [],
  saidBy: new Map(),
  names: new Map(),
  naming: null,
  caughtUp: false,
  translated: true,
  voicesRead: true,
  corrections: 0,
  justCorrected: new Map(),
  originalsShown: new Set(),
};

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: (place, { correction }) =>
    changed(place, ({ justCorrected }) => ({
      justCorrected: new Map([...justCorrected].filter(([, last]) => last !== correction)),
    })),
  circle_tapped: (place, { bubble: id }) =>
    changed(place, ({ bubbles }) =>
      bubbles.some((bubble) => bubble.id === id) ? { naming: { bubble: id, remember: true } } : {},
    ),
  bubble_tapped: (place, { bubble }) =>
    changed(place, ({ originalsShown }) => ({
      originalsShown: originalsShown.has(bubble)
        ? new Set([...originalsShown].filter((id) => id !== bubble))
        : new Set([...originalsShown, bubble]),
    })),
  remember_tapped: (place) =>
    changed(place, ({ naming }) => (naming === null ? {} : { naming: { ...naming, remember: !naming.remember } })),
  name_saved: (place, { name }) => {
    const card = namingShown(place);
    if (card === null) {
      return unchanged(place);
    }
    const { bubble, remember } = card;
    const message = { kind: "name_voice", bubble, name, remember } as const;
    return { place: namingShut(place).place, effects: [{ kind: "tell_session", connection: "text", message }] };
  },
};

export function namingShut(place: Place): Step {
  return changed(place, () => ({ naming: null }));
}

function changed(place: Place, change: (conversation: ConversationPart) => Partial<ConversationPart>): Step {
  if (place.kind === "in_session") {
    const { conversation } = place;
    return { place: { ...place, conversation: { ...conversation, ...change(conversation) } }, effects: [] };
  }
  if (place.kind === "session_ended" && "conversation" in place.was) {
    const { conversation } = place.was;
    const was = { ...place.was, conversation: { ...conversation, ...change(conversation) } };
    return { place: { ...place, was }, effects: [] };
  }
  return unchanged(place);
}

type ConversationTold = Extract<
  ToPhone,
  {
    readonly kind:
      | "caught_up"
      | "people_here"
      | "said_by"
      | "voice_named"
      | "not_translated"
      | "voices_not_read"
      | "bubble"
      | "bubble_gone";
  }
>;

export function conversationTold(place: PlaceOf<"in_session">, message: ConversationTold): Step {
  switch (message.kind) {
    case "caught_up":
      return changed(place, () => ({ caughtUp: true }));
    case "people_here":
      return { place: { ...place, here: message.count }, effects: [] };
    case "said_by":
      return afterSaidBy(place, message);
    case "voice_named":
      return changed(place, ({ names }) => ({ names: new Map(names).set(message.voice, message.name) }));
    case "not_translated":
      return changed(place, () => ({ translated: false }));
    case "voices_not_read":
      return changed(place, () => ({ voicesRead: false }));
    case "bubble":
      return changed(place, ({ bubbles }) => ({
        bubbles: [...new Map([...bubbles, message].map((bubble) => [bubble.id, bubble])).values()],
      }));
    case "bubble_gone":
      return changed(place, ({ bubbles, naming }) => ({
        bubbles: bubbles.filter(({ id }) => id !== message.id),
        naming: naming?.bubble === message.id ? null : naming,
      }));
  }
}

export const CORRECTED_SHOWN_FOR_SECONDS = 2;

function afterSaidBy(place: PlaceOf<"in_session">, { voice, bubbles }: SaidBy): Step {
  const { corrections, justCorrected } = place.conversation;
  const saidBy = new Map([...place.conversation.saidBy, ...bubbles.map((id) => [id, voice] as const)]);
  const moved = bubbles.filter((id) => ![null, voice].includes(voiceOf(place.conversation, id)));
  if (moved.length === 0) {
    return changed(place, () => ({ saidBy }));
  }
  const correction = corrections + 1;
  return {
    place: changed(place, () => ({
      saidBy,
      justCorrected: new Map([...justCorrected, ...moved.map((id) => [id, correction] as const)]),
      corrections: correction,
    })).place,
    effects: [
      { kind: "later", seconds: CORRECTED_SHOWN_FOR_SECONDS, happening: { kind: "just_corrected_over", correction } },
    ],
  };
}

function voiceOf({ saidBy }: ConversationPart, bubble: TurnId): VoiceNumber | null {
  return saidBy.get(bubble) ?? null;
}

export function conversationOn(place: Place): ConversationPart | null {
  const session = place.kind === "session_ended" ? place.was : place;
  return "conversation" in session && session.conversation.caughtUp ? session.conversation : null;
}

export interface ConversationShown {
  readonly notices: readonly string[];
  readonly feed: readonly FeedEntry[];
}

export function conversationShown(conversation: ConversationPart): ConversationShown {
  return {
    notices: [
      ...(conversation.voicesRead ? [] : ["Couldn't load saved voices."]),
      ...(conversation.translated ? [] : ["This session isn't translated."]),
    ],
    feed: feedShown(conversation),
  };
}

interface FeedEntry {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
}

export interface BubbleShown {
  readonly id: TurnId;
  readonly voice: VoiceShown | null;
  readonly words: string;
  readonly unfinished: boolean;
  readonly original: { readonly words: string; readonly shown: boolean } | null;
  readonly notCaptioned: string | null;
}

interface VoiceShown {
  readonly name: string;
  readonly named: { readonly letter: string; readonly colour: number } | null;
  readonly corrected: boolean;
}

function feedShown(conversation: ConversationPart): readonly FeedEntry[] {
  const voices = conversation.bubbles.map(({ id }) => voiceOf(conversation, id));
  return conversation.bubbles.map((bubble, at) => ({
    bubble: bubbleShown(conversation, bubble),
    opensRun: at === 0 || voices[at] !== voices[at - 1],
  }));
}

function bubbleShown(conversation: ConversationPart, bubble: Bubble): BubbleShown {
  const { id, caption, heard, progress } = bubble;
  const { names, justCorrected, originalsShown } = conversation;
  const voice = voiceOf(conversation, id);
  const isTranslated = caption !== "" && caption !== heard;
  return {
    id,
    voice: voice === null ? null : voiceShown(names.get(voice), voice, justCorrected.has(id)),
    words: wordsOn(bubble),
    unfinished: progress === "on_its_way",
    original: heard !== null && isTranslated ? { words: heard, shown: originalsShown.has(id) } : null,
    notCaptioned: progress === "not_captioned" && caption === "" ? "Couldn't translate this." : null,
  };
}

const wordsOn = ({ caption, heard }: Bubble) => caption || (heard ?? "");

const SPEAKER_COLOURS = 6;

function voiceShown(named: string | undefined, voice: VoiceNumber, corrected: boolean): VoiceShown {
  const [first] = new Intl.Segmenter().segment(named ?? "");
  return {
    name: named ?? `Voice ${voice}`,
    named:
      first === undefined
        ? null
        : { letter: first.segment.toLocaleUpperCase(), colour: ((voice - 1) % SPEAKER_COLOURS) + 1 },
    corrected,
  };
}

export interface NamingShown extends Naming {
  readonly said: string;
  readonly name: string;
}

export function namingShown(place: Place): NamingShown | null {
  if (place.kind !== "in_session" || place.conversation.naming === null) {
    return null;
  }
  const { naming, names, bubbles } = place.conversation;
  const voice = voiceOf(place.conversation, naming.bubble);
  const bubble = bubbles.find(({ id }) => id === naming.bubble);
  return voice === null || bubble === undefined
    ? null
    : { ...naming, said: wordsOn(bubble), name: names.get(voice) ?? "" };
}
