import type { Bubble, LanguagesChanged, SaidBy, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import type { ConversationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type ConversationPart, type Naming, type Note, type Place, type PlaceOf, seenIn, sessionOn } from "./place";
import { nameOf } from "./readable";
import { type AtPlaces, type Handlers, mayComeLate, onlyHappensAt, type StepTo } from "./step";

export const nothingSaid: ConversationPart = {
  bubbles: [],
  saidBy: new Map<TurnId, VoiceNumber | null>(),
  names: new Map<VoiceNumber, string>(),
  notes: [],
  caughtUp: null,
  corrections: 0,
  justCorrected: new Map<TurnId, number>(),
  originalsShown: new Set<TurnId>(),
};

type Change<Told extends readonly unknown[]> = (
  conversation: ConversationPart,
  ...told: Told
) => Partial<ConversationPart>;

const inSession = <Told extends readonly unknown[]>(change: Change<Told>): AtPlaces<Told> => ({
  in_session: (place, ...told) => ({ to: changed(place, change(place.conversation, ...told)), effects: [] }),
});

const inOrAfterSession = <Told extends readonly unknown[]>(change: Change<Told>): AtPlaces<Told> => ({
  ...inSession(change),
  session_ended: (place, ...told) => {
    const was = seenIn(place.was);
    if (was === null) {
      return { to: place, effects: [] };
    }
    const conversation = { ...was.conversation, ...change(was.conversation, ...told) };
    return { to: { ...place, was: { ...was, conversation } }, effects: [] };
  },
});

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: mayComeLate(
    inOrAfterSession(({ justCorrected }, { correction }) => ({
      justCorrected: new Map([...justCorrected].filter(([, last]) => last !== correction)),
    })),
  ),
  circle_tapped: onlyHappensAt(
    inSession(({ bubbles, caughtUp }, { bubble: id }) =>
      caughtUp !== null && bubbles.some((bubble) => bubble.id === id) ? naming({ bubble: id, remember: false }) : {},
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
    inSession(({ caughtUp }) => {
      const card = caughtUp?.naming ?? null;
      return card === null ? {} : naming({ ...card, remember: !card.remember });
    }),
  ),
  name_saved: onlyHappensAt({
    in_session: (place, { name }) => {
      const card = namingShown(place);
      if (card === null) {
        return { to: place, effects: [] };
      }
      const { bubble, remember } = card;
      const message = { kind: "name_voice", bubble, name, remember } as const;
      return { to: namingShut(place), effects: [{ kind: "tell_session", connection: "text", message }] };
    },
  }),
};

const naming = (card: Naming | null): Partial<ConversationPart> => ({ caughtUp: { naming: card } });

export function namingShut(place: PlaceOf<"in_session">): PlaceOf<"in_session"> {
  return changed(place, place.conversation.caughtUp === null ? {} : naming(null));
}

function changed(place: PlaceOf<"in_session">, change: Partial<ConversationPart>): PlaceOf<"in_session"> {
  return { ...place, conversation: { ...place.conversation, ...change } };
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
  caught_up: onlyHappensAt(inSession(({ caughtUp }) => ({ caughtUp: caughtUp ?? { naming: null } }))),
  people_here: onlyHappensAt({ in_session: (place, { count }) => ({ to: { ...place, here: count }, effects: [] }) }),
  languages_changed: onlyHappensAt(
    inSession((conversation, message) => ({ notes: noted(conversation, noteOf(message)) })),
  ),
  said_by: onlyHappensAt({ in_session: afterSaidBy }),
  voice_named: onlyHappensAt(
    inSession(({ names }, { voice, name }) => ({ names: new Map([...names, [voice, name]]) })),
  ),
  voices_not_read: onlyHappensAt(
    inSession((conversation) => ({
      notes: noted(
        conversation,
        "Voices couldn't be loaded, so this session won't recognise or remember anyone. Captions carry on, and " +
          "nothing needs doing.",
      ),
    })),
  ),
  bubble: onlyHappensAt(
    inSession(({ bubbles }, message) => ({
      bubbles: [...new Map([...bubbles, message].map((bubble) => [bubble.id, bubble])).values()],
    })),
  ),
  bubble_gone: onlyHappensAt(
    inSession(({ bubbles, caughtUp }, gone) => ({
      bubbles: bubbles.filter(({ id }) => id !== gone.id),
      caughtUp: caughtUp?.naming?.bubble === gone.id ? { naming: null } : caughtUp,
    })),
  ),
};

export const CORRECTED_SHOWN_FOR_SECONDS = 2;

function afterSaidBy(place: PlaceOf<"in_session">, { voice, bubbles }: SaidBy): StepTo<PlaceOf<"in_session">> {
  const { corrections, justCorrected } = place.conversation;
  const saidBy = new Map([...place.conversation.saidBy, ...bubbles.map((id) => [id, voice] as const)]);
  const moved = bubbles.filter((id) => {
    const was = voiceOf(place.conversation, id);
    return was !== null && was !== voice;
  });
  if (moved.length === 0) {
    return { to: changed(place, { saidBy }), effects: [] };
  }
  const correction = corrections + 1;
  return {
    to: changed(place, {
      saidBy,
      justCorrected: new Map([...justCorrected, ...moved.map((id) => [id, correction] as const)]),
      corrections: correction,
    }),
    effects: [
      { kind: "later", seconds: CORRECTED_SHOWN_FOR_SECONDS, happening: { kind: "just_corrected_over", correction } },
    ],
  };
}

function voiceOf({ saidBy }: ConversationPart, bubble: TurnId): VoiceNumber | null {
  return saidBy.get(bubble) ?? null;
}

function noted({ notes, bubbles }: ConversationPart, text: string): readonly Note[] {
  const after = bubbles.reduce<TurnId | null>((last, { id }) => (last === null || id > last ? id : last), null);
  return [...notes, { id: notes.length, after, text }];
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
  const conversation = conversationHeld(place);
  return conversation === null || conversation.caughtUp === null ? null : conversation;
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
  readonly ends: EndShown;
  readonly original: { readonly words: string; readonly shown: boolean } | null;
}

type EndShown = { readonly kind: "on_its_way" } | { readonly kind: "ended"; readonly notCaptioned: string | null };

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
    for (let note = unshown[0]; note !== undefined && isBefore(note, bubble); note = unshown[0]) {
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

const isBefore = ({ after }: Note, { id }: Bubble) => after === null || after < id;

function noteShown({ id, text }: Note): FeedEntry {
  return { kind: "note", id, text };
}

function bubbleShown(conversation: ConversationPart, bubble: Bubble): BubbleShown {
  const { id, caption, heard } = bubble;
  const { names, justCorrected, originalsShown } = conversation;
  const voice = voiceOf(conversation, id);
  const isTranslated = caption !== "" && caption !== heard;
  return {
    id,
    voice: voice === null ? null : voiceShown(names.get(voice) ?? null, voice, justCorrected.has(id)),
    words: wordsOn(bubble),
    ends: endShown(bubble),
    original: heard !== null && isTranslated ? { words: heard, shown: originalsShown.has(id) } : null,
  };
}

const wordsOn = ({ caption, heard }: Bubble) => (caption === "" && heard !== null ? heard : caption);

function endShown({ caption, progress }: Bubble): EndShown {
  switch (progress) {
    case "on_its_way":
      return { kind: "on_its_way" };
    case "written":
      return { kind: "ended", notCaptioned: null };
    case "not_captioned":
      return {
        kind: "ended",
        notCaptioned: caption === "" ? "These are the words as heard." : "The session ended before this was finished.",
      };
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

export const voicesNameableShown = (page: PageHeld): boolean => sessionOn(pageIn(page).place) !== null;

export interface NamingShown extends Naming {
  readonly said: string;
  readonly name: string | null;
}

export function namingShown(place: Place): NamingShown | null {
  const conversation = sessionOn(place)?.conversation ?? null;
  const card = conversation?.caughtUp?.naming ?? null;
  if (conversation === null || card === null) {
    return null;
  }
  const { names, bubbles } = conversation;
  const voice = voiceOf(conversation, card.bubble);
  const bubble = bubbles.find(({ id }) => id === card.bubble);
  return voice === null || bubble === undefined
    ? null
    : { ...card, said: wordsOn(bubble), name: names.get(voice) ?? null };
}
