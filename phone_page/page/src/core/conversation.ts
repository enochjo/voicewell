import type { Bubble, LanguagesChanged, SaidBy, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import type { ConversationHappening } from "./happening";
import { nameOf } from "./languages";
import type { ConversationPart, Naming, Note, Place, PlaceOf } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

export const nothingSaid: ConversationPart = {
  bubbles: [],
  saidBy: new Map(),
  names: new Map(),
  notes: [],
  naming: null,
  caughtUp: false,
  translated: true,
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
      bubbles.some((bubble) => bubble.id === id) ? { naming: { bubble: id, remember: false } } : {},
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
      | "languages_changed"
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
    case "languages_changed":
      return changed(place, (conversation) => ({ notes: noted(conversation, noteOf(message)) }));
    case "said_by":
      return afterSaidBy(place, message);
    case "voice_named":
      return changed(place, ({ names }) => ({ names: new Map(names).set(message.voice, message.name) }));
    case "not_translated":
      return changed(place, (conversation) => ({
        translated: false,
        notes: noted(conversation, "This session isn't translated. Everyone reads the words as they were spoken."),
      }));
    case "voices_not_read":
      return changed(place, (conversation) => ({
        notes: noted(
          conversation,
          "Voices couldn't be loaded, so this session won't recognise or remember anyone. Captions carry on, and " +
            "nothing needs doing.",
        ),
      }));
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

function noted({ notes, bubbles }: ConversationPart, text: string): readonly Note[] {
  return [...notes, { id: notes.length, after: Math.max(-1, ...bubbles.map(({ id }) => id)), text }];
}

function noteOf({ change, language, yours }: LanguagesChanged): string {
  const name = nameOf(language);
  const [who, speaks] = yours ? ["You", "speak"] : ["Someone", "speaks"];
  switch (change) {
    case "joined":
      return `${who} joined, speaking ${name}.`;
    case "changed":
      return `${who} now ${speaks} ${name}.`;
    case "left":
      return `Someone who spoke ${name} left.`;
  }
}

export function conversationOn(place: Place): ConversationPart | null {
  const session = place.kind === "session_ended" ? place.was : place;
  return "conversation" in session && session.conversation.caughtUp ? session.conversation : null;
}

export interface ConversationShown {
  readonly listening: string | null;
  readonly feed: readonly FeedEntry[];
}

export function conversationShown(conversation: ConversationPart): ConversationShown {
  return {
    listening: conversation.bubbles.length === 0 ? "Listening. Captions show here as people speak." : null,
    feed: feedShown(conversation),
  };
}

type FeedEntry =
  | { readonly kind: "bubble"; readonly bubble: BubbleShown; readonly opensRun: boolean }
  | { readonly kind: "note"; readonly id: number; readonly text: string };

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
  const feed: FeedEntry[] = [];
  const unshown = [...conversation.notes];
  let before: number | null | undefined;
  for (const bubble of conversation.bubbles) {
    for (let note = unshown[0]; note !== undefined && note.after < bubble.id; note = unshown[0]) {
      feed.push(noteShown(note));
      unshown.shift();
      before = undefined;
    }
    const voice = voiceOf(conversation, bubble.id);
    feed.push({ kind: "bubble", bubble: bubbleShown(conversation, bubble), opensRun: before !== voice });
    before = voice;
  }
  return [...feed, ...unshown.map(noteShown)];
}

function noteShown({ id, text }: Note): FeedEntry {
  return { kind: "note", id, text };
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
    notCaptioned: progress === "not_captioned" ? whyNotCaptioned(bubble) : null,
  };
}

const wordsOn = ({ caption, heard }: Bubble) => caption || (heard ?? "");

const whyNotCaptioned = ({ caption }: Bubble) =>
  caption === "" ? "These are the words as heard." : "The session ended before this was finished.";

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
