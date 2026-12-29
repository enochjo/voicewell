import type { Bubble, LanguagesChanged, SaidBy, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import type { Effect } from "./effect";
import type { ConversationHappening } from "./happening";
import { nameOf } from "./languages";
import { changes, type StepTo, stays } from "./machine";
import { seenIn } from "./over";
import { type Place, type PlaceOf, sessionOn } from "./place";
import type { ConversationPart, Naming, Note } from "./said";
import { type AtPlaces, type Handlers, mayComeLate, onlyHappensAt } from "./step";

type Change<Told extends readonly unknown[]> = (
  conversation: ConversationPart,
  ...told: Told
) => Partial<ConversationPart>;

const inSession = <Told extends readonly unknown[]>(change: Change<Told>): AtPlaces<Told> => ({
  in_session: (place, ...told) => conversationNow(place, change(place.conversation, ...told), []),
});

const inOrAfterSession = <Told extends readonly unknown[]>(change: Change<Told>): AtPlaces<Told> => ({
  ...inSession(change),
  session_ended: (place, ...told) => {
    const was = seenIn(place.was);
    if (was === null) {
      return stays(place, []);
    }
    const conversation = { ...was.conversation, ...change(was.conversation, ...told) };
    return changes(place, { was: changes(was, { conversation }, []) }, []);
  },
});

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: mayComeLate(
    inOrAfterSession(({ justCorrected }, { correction }) => ({
      justCorrected: new Map([...justCorrected].filter(([, last]) => last !== correction)),
    })),
  ),
  circle_tapped: onlyHappensAt(
    inSession(({ bubbles }, { bubble: id }) =>
      bubbles.some((bubble) => bubble.id === id) ? { naming: { bubble: id, remember: false } } : {},
    ),
  ),
  bubble_tapped: onlyHappensAt(
    inOrAfterSession(({ originalsShown }, { bubble }) => ({
      originalsShown: originalsShown.has(bubble)
        ? new Set([...originalsShown].filter((id) => id !== bubble))
        : new Set([...originalsShown, bubble]),
    })),
  ),
  remember_tapped: onlyHappensAt(
    inSession(({ naming }) => (naming === null ? {} : { naming: { ...naming, remember: !naming.remember } })),
  ),
  name_saved: onlyHappensAt({
    in_session: (place, { name }) => {
      const card = namingShown(place);
      if (card === null) {
        return stays(place, []);
      }
      const { bubble, remember } = card;
      const message = { kind: "name_voice", bubble, name, remember } as const;
      return namingShut(place, [{ kind: "tell_session", connection: "text", message }]);
    },
  }),
};

export const namingShut = (place: PlaceOf<"in_session">, effects: readonly Effect[]): StepTo<PlaceOf<"in_session">> =>
  conversationNow(place, { naming: null }, effects);

function conversationNow(
  place: PlaceOf<"in_session">,
  change: Partial<ConversationPart>,
  effects: readonly Effect[],
): StepTo<PlaceOf<"in_session">> {
  return changes(place, { conversation: { ...place.conversation, ...change } }, effects);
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

export const conversationTold: Handlers<ConversationTold> = {
  caught_up: onlyHappensAt(inSession(() => ({ caughtUp: true }))),
  people_here: onlyHappensAt({ in_session: (place, { count }) => changes(place, { here: count }, []) }),
  languages_changed: onlyHappensAt(inSession((conversation, message) => ({ notes: noted(conversation, message) }))),
  said_by: onlyHappensAt({ in_session: afterSaidBy }),
  voice_named: onlyHappensAt(
    inSession(({ names }, { voice, name }) => ({ names: new Map([...names, [voice, name]]) })),
  ),
  voices_not_read: onlyHappensAt(inSession((conversation, message) => ({ notes: noted(conversation, message) }))),
  bubble: onlyHappensAt(
    inSession(({ bubbles }, message) => ({
      bubbles: [...new Map([...bubbles, message].map((bubble) => [bubble.id, bubble])).values()],
    })),
  ),
  bubble_gone: onlyHappensAt(
    inSession(({ bubbles, naming }, gone) => ({
      bubbles: bubbles.filter(({ id }) => id !== gone.id),
      naming: naming?.bubble === gone.id ? null : naming,
    })),
  ),
};

export const CORRECTED_SHOWN_FOR_SECONDS = 2;

function afterSaidBy(place: PlaceOf<"in_session">, { voice, bubbles }: SaidBy): StepTo<PlaceOf<"in_session">> {
  const { justCorrected } = place.conversation;
  const saidBy = new Map([...place.conversation.saidBy, ...bubbles.map((id) => [id, voice] as const)]);
  const moved = bubbles.filter((id) => {
    const was = voiceOf(place.conversation, id);
    return was !== null && was !== voice;
  });
  if (moved.length === 0) {
    return conversationNow(place, { saidBy }, []);
  }
  const correction = 1 + Math.max(0, ...justCorrected.values());
  const corrected = new Map([...justCorrected, ...moved.map((id) => [id, correction] as const)]);
  return conversationNow(place, { saidBy, justCorrected: corrected }, [
    { kind: "later", seconds: CORRECTED_SHOWN_FOR_SECONDS, happening: { kind: "just_corrected_over", correction } },
  ]);
}

function voiceOf({ saidBy }: ConversationPart, bubble: TurnId): VoiceNumber | null {
  return saidBy.get(bubble) ?? null;
}

function noted({ notes, bubbles }: ConversationPart, told: Note["told"]): readonly Note[] {
  return [...notes, { id: notes.length, after: Math.max(-1, ...bubbles.map(({ id }) => id)), told }];
}

function noteSays(told: Note["told"]): string {
  switch (told.kind) {
    case "languages_changed":
      return changeSays(told);
    case "voices_not_read":
      return "Voices couldn't be loaded, so this session won't recognise or remember anyone. Captions carry on, and nothing needs doing.";
  }
}

function changeSays({ change, language, yours }: LanguagesChanged): string {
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
  const conversation = conversationHeld(place);
  return conversation?.caughtUp ? conversation : null;
}

function conversationHeld(place: Place): ConversationPart | null {
  switch (place.kind) {
    case "in_session":
      return place.conversation;
    case "session_ended":
      return seenIn(place.was)?.conversation ?? null;
    case "start":
    case "starting_up":
    case "joining":
      return null;
  }
}

export interface ConversationShown {
  readonly listening: string | null;
  readonly feed: readonly FeedEntry[];
  readonly originalsShown: ReadonlySet<TurnId>;
}

export function conversationShown(conversation: ConversationPart): ConversationShown {
  return {
    listening: conversation.bubbles.length === 0 ? "Listening. Captions show here as people speak." : null,
    feed: feedShown(conversation),
    originalsShown: conversation.originalsShown,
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
  let before: VoiceNumber | null | undefined;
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

function noteShown({ id, told }: Note): FeedEntry {
  return { kind: "note", id, text: noteSays(told) };
}

function bubbleShown(conversation: ConversationPart, bubble: Bubble): BubbleShown {
  const { id, caption, heard, progress } = bubble;
  const { names, justCorrected, originalsShown } = conversation;
  const voice = voiceOf(conversation, id);
  const isTranslated = caption !== "" && caption !== heard;
  return {
    id,
    voice: voice === null ? null : voiceShown(names.get(voice) ?? null, voice, justCorrected.has(id)),
    words: wordsOn(bubble),
    unfinished: isUnfinished(progress),
    original: heard !== null && isTranslated ? { words: heard, shown: originalsShown.has(id) } : null,
    notCaptioned: whyNotCaptioned(bubble),
  };
}

function isUnfinished(progress: Bubble["progress"]): boolean {
  switch (progress) {
    case "on_its_way":
      return true;
    case "written":
    case "not_captioned":
      return false;
  }
}

const wordsOn = ({ caption, heard }: Bubble) => caption || (heard ?? "");

function whyNotCaptioned({ caption, progress }: Bubble): string | null {
  switch (progress) {
    case "on_its_way":
    case "written":
      return null;
    case "not_captioned":
      return caption === "" ? "These are the words as heard." : "The session ended before this was finished.";
  }
}

const SPEAKER_COLOURS = 6;

function voiceShown(named: string | null, voice: VoiceNumber, corrected: boolean): VoiceShown {
  const [first] = new Intl.Segmenter("en").segment(named ?? "");
  return {
    name: named ?? `Voice ${voice}`,
    named:
      first === undefined ? null : { letter: first.segment.toUpperCase(), colour: ((voice - 1) % SPEAKER_COLOURS) + 1 },
    corrected,
  };
}

export interface NamingShown extends Naming {
  readonly said: string;
  readonly name: string;
}

export function namingShown(place: Place): NamingShown | null {
  const conversation = sessionOn(place)?.conversation ?? null;
  if (conversation === null || conversation.naming === null) {
    return null;
  }
  const { naming, names, bubbles } = conversation;
  const voice = voiceOf(conversation, naming.bubble);
  const bubble = bubbles.find(({ id }) => id === naming.bubble);
  return voice === null || bubble === undefined
    ? null
    : { ...naming, said: wordsOn(bubble), name: names.get(voice) ?? "" };
}
