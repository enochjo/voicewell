import type { MadeName } from "../wire/front_desk_asks";
import type { Bubble, LanguagesChanged, SaidBy, ToPhone, TurnId, VoiceNumber } from "../wire/session_messages";
import type { ConversationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { changes, type StepTo, stays } from "./machine";
import { cardIn, type NamingCard, namingOpened, namingShut, namingWithout, rememberTapped } from "./naming";
import { type Place, sessionOn } from "./place";
import { nameOf } from "./readable";
import { type ConversationPart, conversationCaughtUp, type Note, onceCaughtUp } from "./said";
import { type AtPlaces, type Handlers, mayComeLate, onlyHappensAt } from "./step";

type Moves<Told extends readonly unknown[]> = (was: ConversationPart, ...told: Told) => StepTo<ConversationPart>;

const inSession = <Told extends readonly unknown[]>(moves: Moves<Told>): AtPlaces<Told> => ({
  in_session: (place, ...told) => changes(place, { conversation: moves(place.conversation, ...told) }, []),
});

const inOrAfterSession = <Told extends readonly unknown[]>(moves: Moves<Told>): AtPlaces<Told> => ({
  ...inSession(moves),
  session_ended: (place, ...told) => changes(place, { conversation: moves(place.conversation, ...told) }, []),
});

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: mayComeLate(
    inOrAfterSession((was, { correction }) =>
      changes(was, { justCorrected: new Map([...was.justCorrected].filter(([, last]) => last !== correction)) }, []),
    ),
  ),
  circle_tapped: onlyHappensAt({
    in_session: (place, { bubble: id }) =>
      onceCaughtUp(place.conversation)?.bubbles.some((bubble) => bubble.id === id) === true
        ? changes(place, { naming: namingOpened(place.naming, id) }, [])
        : stays(place, []),
  }),
  bubble_tapped: onlyHappensAt(
    inOrAfterSession((was, { bubble }) => changes(was, { originalsShown: flipped(was.originalsShown, bubble) }, [])),
  ),
  remember_tapped: onlyHappensAt({
    in_session: (place) => changes(place, { naming: rememberTapped(place.naming) }, []),
  }),
  name_saved: onlyHappensAt({
    in_session: (place, { name }) => {
      const card = namingShown(place);
      if (card === null) {
        return stays(place, []);
      }
      const { bubble, remember } = card;
      const message = { kind: "name_voice", bubble, name, remember } as const;
      return changes(place, { naming: namingShut(place.naming) }, [
        { kind: "tell_session", connection: "text", message },
      ]);
    },
  }),
};

const flipped = (shown: ReadonlySet<TurnId>, bubble: TurnId): ReadonlySet<TurnId> =>
  new Set(shown.has(bubble) ? [...shown].filter((id) => id !== bubble) : [...shown, bubble]);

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
  caught_up: onlyHappensAt(inSession(conversationCaughtUp)),
  people_here: onlyHappensAt({ in_session: (place, here) => changes(place, { here }, []) }),
  languages_changed: onlyHappensAt(inSession(noted)),
  said_by: onlyHappensAt(inSession(afterSaidBy)),
  voice_named: onlyHappensAt(
    inSession((was, { voice, name }) => changes(was, { names: new Map([...was.names, [voice, name]]) }, [])),
  ),
  voices_not_read: onlyHappensAt(inSession(noted)),
  bubble: onlyHappensAt(
    inSession((was, message) => {
      const bubbles = new Map([...was.bubbles, message].map((bubble) => [bubble.id, bubble]));
      return changes(was, { bubbles: [...bubbles.values()] }, []);
    }),
  ),
  bubble_gone: onlyHappensAt({
    in_session: (place, gone) => {
      const { conversation, naming } = place;
      const bubbles = conversation.bubbles.filter(({ id }) => id !== gone.id);
      return changes(
        place,
        { conversation: changes(conversation, { bubbles }, []), naming: namingWithout(naming, gone.id) },
        [],
      );
    },
  }),
};

export const CORRECTED_SHOWN_FOR_SECONDS = 2;

function afterSaidBy(was: ConversationPart, { voice, bubbles }: SaidBy): StepTo<ConversationPart> {
  const { justCorrected } = was;
  const saidBy = new Map([...was.saidBy, ...bubbles.map((id) => [id, voice] as const)]);
  const moved = bubbles.filter((id) => {
    const before = voiceOf(was, id);
    return before !== null && before !== voice;
  });
  if (moved.length === 0) {
    return changes(was, { saidBy }, []);
  }
  const correction = 1 + Math.max(0, ...justCorrected.values());
  const corrected = new Map([...justCorrected, ...moved.map((id) => [id, correction] as const)]);
  return changes(was, { saidBy, justCorrected: corrected }, [
    { kind: "later", seconds: CORRECTED_SHOWN_FOR_SECONDS, happening: { kind: "just_corrected_over", correction } },
  ]);
}

function voiceOf({ saidBy }: ConversationPart, bubble: TurnId): VoiceNumber | null {
  return saidBy.get(bubble) ?? null;
}

function noted(was: ConversationPart, told: Note["told"]): StepTo<ConversationPart> {
  const { notes, bubbles } = was;
  const after = bubbles.reduce<TurnId | null>((last, { id }) => (last === null || id > last ? id : last), null);
  return changes(was, { notes: [...notes, { id: notes.length, after, told }] }, []);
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
  switch (place.kind) {
    case "in_session":
    case "session_ended":
      return onceCaughtUp(place.conversation);
    case "start":
    case "starting_up":
    case "joining":
      return null;
  }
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
  readonly ends: EndShown;
  readonly original: { readonly words: string; readonly shown: boolean } | null;
}

type EndShown = { readonly kind: "on_its_way" } | { readonly kind: "ended"; readonly notCaptioned: string | null };

interface VoiceShown {
  readonly name: string;
  readonly nameIt: string;
  readonly named: { readonly letter: string; readonly colour: number } | null;
  readonly corrected: boolean;
}

function feedShown(conversation: ConversationPart): readonly FeedEntry[] {
  const feed: FeedEntry[] = [];
  const unshown = [...conversation.notes];
  let before: VoiceNumber | null | undefined;
  for (const bubble of conversation.bubbles) {
    let [note] = unshown;
    while (note !== undefined && isBefore(note, bubble)) {
      feed.push(noteShown(note));
      unshown.shift();
      [note] = unshown;
      before = undefined;
    }
    const voice = voiceOf(conversation, bubble.id);
    feed.push({ kind: "bubble", bubble: bubbleShown(conversation, bubble), opensRun: before !== voice });
    before = voice;
  }
  return [...feed, ...unshown.map(noteShown)];
}

const isBefore = ({ after }: Note, { id }: Bubble) => after === null || after < id;

function noteShown({ id, told }: Note): FeedEntry {
  return { kind: "note", id, text: noteSays(told) };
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

function firstLetter(name: MadeName): string | null {
  const [first] = new Intl.Segmenter("en").segment(name);
  return first === undefined ? null : first.segment.toUpperCase();
}

function voiceShown(named: MadeName | null, voice: VoiceNumber, corrected: boolean): VoiceShown {
  const name = named === null ? `Voice ${voice}` : `${named}`;
  const letter = named === null ? null : firstLetter(named);
  return {
    name,
    nameIt: `Name ${name}`,
    named: letter === null ? null : { letter, colour: ((voice - 1) % SPEAKER_COLOURS) + 1 },
    corrected,
  };
}

export const voicesNameableShown = (page: PageHeld): boolean => sessionOn(pageIn(page).place) !== null;

export interface NamingShown extends NamingCard {
  readonly said: string;
  readonly name: string | null;
}

const typedAs = (name: MadeName | null): string | null => (name === null ? null : `${name}`);

export function namingShown(place: Place): NamingShown | null {
  const session = sessionOn(place);
  const card = session === null ? null : cardIn(session.naming);
  if (session === null || card === null) {
    return null;
  }
  const { conversation } = session;
  const { names, bubbles } = conversation;
  const voice = voiceOf(conversation, card.bubble);
  const bubble = bubbles.find(({ id }) => id === card.bubble);
  return voice === null || bubble === undefined
    ? null
    : { ...card, said: `“${wordsOn(bubble)}”`, name: typedAs(names.get(voice) ?? null) };
}
