import type { Bubble, Corrected, SessionLanguages, ToPhone } from "../wire/session_messages";
import type { ConversationHappening } from "./happening";
import { nameOf } from "./languages";
import {
  type BubbleChange,
  type ConversationPart,
  hasJoined,
  type Naming,
  type Note,
  type Place,
  type PlaceOf,
} from "./place";
import { type Handlers, type Step, unchanged } from "./step";

export const nothingSaid: ConversationPart = {
  bubbles: [],
  names: new Map(),
  notes: [],
  naming: null,
  caughtUp: false,
  sourceLanguages: [],
  corrections: 0,
  justCorrected: new Map(),
};

export const conversationHandlers: Handlers<ConversationHappening> = {
  just_corrected_over: (place, { correction }) =>
    changed(place, ({ justCorrected }) => ({
      justCorrected: new Map([...justCorrected].filter(([, last]) => last.correction !== correction)),
    })),
  circle_tapped: (place, { bubble: id }) =>
    changed(place, (conversation) => {
      const bubble = voiced(conversation, id);
      if (bubble === undefined) {
        return {};
      }
      const words = [...bubble.final, ...bubble.partial];
      return { naming: { bubble: id, said: (words.length > 0 ? words : bubble.heard).join(" "), remember: false } };
    }),
  remember_tapped: (place) =>
    changed(place, ({ naming }) => (naming === null ? {} : { naming: { ...naming, remember: !naming.remember } })),
  name_saved: (place, { name }) => {
    const card = namingShown(place);
    if (card === null) {
      return unchanged(place);
    }
    const { voice, remember } = card;
    const message = { kind: "name_voice", voice, name, remember } as const;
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
    readonly kind: "session_languages" | "corrected" | "voice_named" | "voices_not_read" | "bubble" | "bubble_gone";
  }
>;

export function conversationTold(place: PlaceOf<"in_session">, message: ConversationTold): Step {
  switch (message.kind) {
    case "session_languages":
      return afterLanguagesTold(place, message);
    case "corrected":
      return afterCorrected(place, message);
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
      return changed(place, ({ bubbles }) => ({ bubbles: bubblesAfter(bubbles, { sent: [message], gone: [] }) }));
    case "bubble_gone":
      return changed(place, ({ bubbles }) => ({ bubbles: bubblesAfter(bubbles, { sent: [], gone: [message.id] }) }));
  }
}

function bubblesAfter(
  shown: readonly Bubble[],
  { sent, gone }: { readonly sent: readonly Bubble[]; readonly gone: readonly number[] },
): readonly Bubble[] {
  const bubbles = new Map([...shown, ...sent].map((bubble) => [bubble.id, bubble]));
  for (const id of gone) {
    bubbles.delete(id);
  }
  return [...bubbles.values()];
}

export const CORRECTED_SHOWN_FOR_SECONDS = 2;

function afterCorrected(place: PlaceOf<"in_session">, { bubbles: sent, gone }: Corrected): Step {
  const { bubbles, corrections, justCorrected: before } = place.conversation;
  const correction = corrections + 1;
  const justCorrected = new Map(before);
  for (const now of sent) {
    const was = bubbles.find((bubble) => bubble.id === now.id);
    const change = was === undefined ? null : changeMade({ was, now });
    if (change !== null) {
      justCorrected.set(now.id, { correction, change });
    }
  }
  return {
    place: changed(place, () => ({
      bubbles: bubblesAfter(bubbles, { sent, gone }),
      justCorrected,
      corrections: correction,
    })).place,
    effects: [
      { kind: "later", seconds: CORRECTED_SHOWN_FOR_SECONDS, happening: { kind: "just_corrected_over", correction } },
    ],
  };
}

function noted({ notes, bubbles }: ConversationPart, text: string): readonly Note[] {
  return [...notes, { id: notes.length, after: Math.max(-1, ...bubbles.map(({ id }) => id)), text }];
}

function afterLanguagesTold(place: PlaceOf<"in_session">, message: SessionLanguages): Step {
  const { conversation } = place;
  const { spoken, language } = message;
  const before = conversation.sourceLanguages;
  const joined = hasJoined(place);
  const isChange = spoken.length !== before.length || spoken.some((code) => !before.includes(code));
  const notes =
    joined && isChange && (before.length > 0 || conversation.caughtUp) && language !== null
      ? noted(conversation, noteOf(before, message, language))
      : conversation.notes;
  const caughtUp = conversation.caughtUp || (message.yours && message.change === "joined" && language !== null);
  return {
    place: {
      ...place,
      speaks: place.speaks ?? (joined ? null : (spoken[0] ?? null)),
      here: message.here,
      conversation: { ...conversation, sourceLanguages: spoken, notes, caughtUp },
    },
    effects: [],
  };
}

function noteOf(before: readonly string[], message: SessionLanguages, language: string): string {
  const name = nameOf(language);
  if (message.change === "left") {
    return `Someone who spoke ${name} left, so it is no longer translated.`;
  }
  const [who, speaks] = message.yours ? ["You", "speak"] : ["Someone", "speaks"];
  const why = message.change === "joined" ? `${who} joined, speaking ${name}.` : `${who} now ${speaks} ${name}.`;
  const gone = before.find((code) => !message.spoken.includes(code));
  const comes = message.spoken.includes(language) && !before.includes(language);
  return [
    why,
    ...(comes ? ["It is now translated."] : []),
    ...(gone === undefined ? [] : [`${nameOf(gone)} is no longer translated.`]),
  ].join(" ");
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
  readonly runs: readonly {
    readonly kind: "final" | "partial";
    readonly words: readonly string[];
    readonly corrected: readonly number[];
  }[];
  readonly cue: string | null;
  readonly beneath: string | null;
  readonly notTranslated: string | null;
}

interface VoiceShown {
  readonly name: string;
  readonly named: { readonly letter: string; readonly colour: number } | null;
  readonly corrected: boolean;
}

function feedShown(conversation: ConversationPart): readonly FeedEntry[] {
  const feed: FeedEntry[] = [];
  const unshown = [...conversation.notes];
  let before: Bubble | null = null;
  for (const bubble of conversation.bubbles) {
    for (let note = unshown[0]; note !== undefined && note.after < bubble.id; note = unshown[0]) {
      feed.push(noteShown(note));
      unshown.shift();
      before = null;
    }
    feed.push({ kind: "bubble", bubble: bubbleShown(conversation, bubble), opensRun: before?.voice !== bubble.voice });
    before = bubble;
  }
  return [...feed, ...unshown.map(noteShown)];
}

function noteShown({ id, text }: Note): FeedEntry {
  return { kind: "note", id, text };
}

function bubbleShown({ names, justCorrected }: ConversationPart, bubble: Bubble): BubbleShown {
  const { id, voice, final, partial, heard } = bubble;
  const change = justCorrected.get(id)?.change;
  const run = (kind: "final" | "partial", words: readonly string[], from: number) => ({
    kind,
    words,
    corrected: words.flatMap((word, at) =>
      change?.kind === "words" && change.words.get(from + at) === word ? [at] : [],
    ),
  });
  return {
    id,
    voice: voice === null ? null : voiceShown(names.get(voice), voice, change?.kind === "voice"),
    runs: [run("final", final, 0), run("partial", partial, final.length)].filter(({ words }) => words.length > 0),
    cue: bubble.speaking ? "• • •" : null,
    beneath: heard.length === 0 ? null : heard.join(" "),
    notTranslated: bubble.not_translated ? "This isn't translated." : null,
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

interface Corrects<Whole> {
  readonly was: Whole;
  readonly now: Whole;
}

function changeMade({ was, now }: Corrects<Bubble>): BubbleChange | null {
  if (was.voice !== now.voice) {
    return { kind: "voice" };
  }
  const words = wordsChanged({ was: [...was.final, ...was.partial], now: [...now.final, ...now.partial] });
  return words.size === 0 ? null : { kind: "words", words };
}

function wordsChanged({ was, now }: Corrects<readonly string[]>): ReadonlyMap<number, string> {
  const kept = mostKept({ was, now });
  const words = new Map<number, string>();
  let from = 0;
  for (const [at, word] of now.entries()) {
    while (from < was.length && was[from] !== word && kept({ from: from + 1, at }) >= kept({ from, at: at + 1 })) {
      from++;
    }
    if (was[from] === word) {
      from++;
    } else {
      words.set(at, word);
    }
  }
  return words;
}

interface Left {
  readonly from: number;
  readonly at: number;
}

function mostKept({ was, now }: Corrects<readonly string[]>): (left: Left) => number {
  const rows: number[][] = [];
  const kept = ({ from, at }: Left) => rows[from]?.[at] ?? 0;
  for (let from = was.length - 1; from >= 0; from--) {
    const row: number[] = [];
    rows[from] = row;
    for (let at = now.length - 1; at >= 0; at--) {
      row[at] =
        was[from] === now[at]
          ? kept({ from: from + 1, at: at + 1 }) + 1
          : Math.max(kept({ from: from + 1, at }), kept({ from, at: at + 1 }));
    }
  }
  return kept;
}

export interface NamingShown extends Naming {
  readonly voice: number;
  readonly name: string;
}

export function namingShown(place: Place): NamingShown | null {
  if (place.kind !== "in_session" || place.conversation.naming === null) {
    return null;
  }
  const { naming, names } = place.conversation;
  const voice = voiced(place.conversation, naming.bubble)?.voice ?? null;
  return voice === null ? null : { ...naming, voice, name: names.get(voice) ?? "" };
}

function voiced({ bubbles }: ConversationPart, id: number): Bubble | undefined {
  return bubbles.find((bubble) => bubble.id === id && bubble.voice !== null);
}
