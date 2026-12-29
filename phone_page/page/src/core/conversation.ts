import type { Bubble, LanguagesChanged, SaidBy, ToPhone } from "../wire/session_messages";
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
  corrections: 0,
  justCorrected: new Map(),
};

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: (place, { correction }) =>
    changed(place, ({ justCorrected }) => ({
      justCorrected: new Map([...justCorrected].filter(([, last]) => last !== correction)),
    })),
  circle_tapped: (place, { bubble: id }) =>
    changed(place, (conversation) => {
      const bubble = conversation.bubbles.find((each) => each.id === id);
      if (bubble === undefined) {
        return {};
      }
      return { naming: { bubble: id, said: bubble.caption || (bubble.heard ?? ""), remember: false } };
    }),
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
  return place.kind === "in_session"
    ? {
        place: { ...place, conversation: { ...place.conversation, ...change(place.conversation) } },
        effects: [],
      }
    : unchanged(place);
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

function voiceOf({ saidBy }: ConversationPart, bubble: number): number | null {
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
  readonly id: number;
  readonly voice: VoiceShown | null;
  readonly caption: string;
  readonly cue: string | null;
  readonly beneath: string | null;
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

function bubbleShown(conversation: ConversationPart, { id, caption, heard, progress }: Bubble): BubbleShown {
  const { names, justCorrected } = conversation;
  const voice = voiceOf(conversation, id);
  return {
    id,
    voice: voice === null ? null : voiceShown(names.get(voice), voice, justCorrected.has(id)),
    caption,
    cue: progress === "on_its_way" ? "• • •" : null,
    beneath: heard,
    notCaptioned: progress === "not_captioned" ? "These are the words as heard." : null,
  };
}

const SPEAKER_COLOURS = 6;

function voiceShown(named: string | undefined, voice: number, corrected: boolean): VoiceShown {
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
  readonly name: string;
}

export function namingShown(place: Place): NamingShown | null {
  if (place.kind !== "in_session" || place.conversation.naming === null) {
    return null;
  }
  const { naming, names } = place.conversation;
  const voice = voiceOf(place.conversation, naming.bubble);
  return voice === null ? null : { ...naming, name: names.get(voice) ?? "" };
}
