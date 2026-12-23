// The conversation: the Bubbles a session sends and the notes among them, who said each, and what a correction changed.
import { type Bubble, bubblesShown, type SessionLanguages, type ToPhone } from "../world/phone_link";
import { nameOf } from "./languages";
import { hasJoined, type Place, type PlaceOf } from "./place";
import { type Effect, type Handlers, type Step, unchanged } from "./step";

/** @public A session's conversation, as a page in it keeps it. */
export interface ConversationPart {
  readonly bubbles: readonly Bubble[];
  // The Voice name last told for each voice.
  readonly names: ReadonlyMap<number, string>;
  readonly notes: readonly Note[];
  // The Voice being named on the card, null while the card is shut.
  readonly naming: Naming | null;
  // Whether it has come whole, with all that was said before the page joined. Until then it doesn't show.
  readonly caughtUp: boolean;
  readonly sourceLanguages: readonly string[];
  // The Bubbles as they were when the session began a correction, while it makes one.
  readonly correcting: readonly Bubble[] | null;
  // How many corrections were told so far, and what the latest ones changed, by Bubble, while it shows.
  readonly corrections: number;
  readonly justCorrected: ReadonlyMap<number, JustCorrected>;
}

// A note in the feed, shown after each Bubble up to the id `after`.
interface Note {
  readonly after: number;
  readonly text: string;
}

// Naming whoever said the Bubble `bubble`, in the words it `said` as its circle was tapped.
interface Naming {
  readonly bubble: number;
  readonly said: string;
}

/** The conversation of a session that has yet to send any of it. */
export const nothingSaid: ConversationPart = {
  bubbles: [],
  names: new Map(),
  notes: [],
  naming: null,
  caughtUp: false,
  sourceLanguages: [],
  correcting: null,
  corrections: 0,
  justCorrected: new Map(),
};

/** Something that happened to the conversation, or as a Voice is named in it. */
export type ConversationHappening =
  // What the correction numbered `correction` changed has shown for its time.
  | { readonly kind: "just_corrected_over"; readonly correction: number }
  // The person tapped the circle beside the Bubble `bubble`.
  | { readonly kind: "circle_tapped"; readonly bubble: number }
  // The person saved `name`, as typed, for whoever said that Bubble.
  | { readonly kind: "name_saved"; readonly name: string }
  // The person tapped beside the card.
  | { readonly kind: "naming_shut" };

/** What the page does on each: nothing outside a session, as it may end or drop at any moment. */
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
      // Words still being translated show beneath as heard.
      const words = [...bubble.translated, ...bubble.spoken];
      return { naming: { bubble: id, said: (words.length > 0 ? words : bubble.heard).join(" ") } };
    }),
  name_saved: (place, { name: typed }) => {
    const card = namingShown(place);
    if (card === null) {
      return unchanged(place);
    }
    const name = typed.trim();
    // The name shows once the session tells every Phone, this one too.
    const telling: readonly Effect[] =
      name === ""
        ? []
        : [{ kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: card.voice, name } }];
    return { place: changed(place, () => ({ naming: null })).place, effects: telling };
  },
  naming_shut: (place) => changed(place, () => ({ naming: null })),
};

// `place` with its conversation changed as `change` says; as it is outside a session.
function changed(place: Place, change: (conversation: ConversationPart) => Partial<ConversationPart>): Step {
  return place.kind === "in_session"
    ? {
        place: { ...place, conversation: { ...place.conversation, ...change(place.conversation) } },
        effects: [],
      }
    : unchanged(place);
}

// What the session tells a Phone of its conversation.
type ConversationTold = Extract<
  ToPhone,
  {
    readonly kind:
      | "session_languages"
      | "voice_changed"
      | "corrected"
      | "voice_named"
      | "voices_not_read"
      | "bubble"
      | "bubble_ended";
  }
>;

/** The page on `place` told `message` of its conversation. */
export function conversationTold(place: PlaceOf<"in_session">, message: ConversationTold): Step {
  switch (message.kind) {
    case "session_languages":
      return afterLanguagesTold(place, message);
    // A correction begins by moving lines to another voice, before it sends any Bubble again. So the Bubbles shown now are
    // the ones to compare with once it is over.
    case "voice_changed":
      return changed(place, ({ bubbles }) => ({ correcting: bubbles }));
    case "corrected":
      return afterCorrected(place);
    case "voice_named":
      return changed(place, ({ names }) => ({ names: new Map(names).set(message.voice, message.name) }));
    // Told the Host's Phone alone, as it is let in.
    case "voices_not_read":
      return changed(place, (conversation) => ({
        notes: noted(
          conversation,
          "Voices couldn't be loaded, so this session won't recognise or remember anyone. Captions carry on, and " +
            "nothing needs doing.",
        ),
      }));
    case "bubble":
    case "bubble_ended":
      return changed(place, ({ bubbles }) => ({ bubbles: bubblesShown([...bubbles, message]) }));
  }
}

// How long what a correction changed stays marked, in seconds. Guessed.
const CORRECTED_FOR = 2;

// The correction now over changed each Bubble sent again since it began. What it changed then shows for a moment.
function afterCorrected(place: PlaceOf<"in_session">): Step {
  const { bubbles, correcting, corrections, justCorrected: before } = place.conversation;
  const correction = corrections + 1;
  const justCorrected = new Map(before);
  for (const was of correcting ?? []) {
    const now = bubbles.find((bubble) => bubble.id === was.id);
    const change = now === undefined ? null : changeMade(was, now);
    if (change !== null) {
      justCorrected.set(was.id, { correction, change });
    }
  }
  return {
    place: changed(place, () => ({ correcting: null, justCorrected, corrections: correction })).place,
    effects: [{ kind: "later", seconds: CORRECTED_FOR, happening: { kind: "just_corrected_over", correction } }],
  };
}

// The notes of a conversation with `text` added, after every Bubble so far.
function noted({ notes, bubbles }: ConversationPart, text: string): readonly Note[] {
  return [...notes, { after: Math.max(-1, ...bubbles.map(({ id }) => id)), text }];
}

// A change of the Source languages is noted once the page has joined, but not its reader's own first choice in a session
// that had none, as the Host's.
function afterLanguagesTold(place: PlaceOf<"in_session">, message: SessionLanguages): Step {
  const { conversation } = place;
  const { spoken, language } = message;
  const before = conversation.sourceLanguages;
  const joined = hasJoined(place);
  const isChange = spoken.length !== before.length || spoken.some((code) => !before.includes(code));
  // A Phone yet to choose its language changes none.
  const notes =
    joined && isChange && (before.length > 0 || conversation.caughtUp) && language !== null
      ? noted(conversation, noteOf(before, message, language))
      : conversation.notes;
  // The session says this Phone joined, speaking its language, once it has sent all its Bubbles so far.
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

// What `message` says a Phone changed, to or from `language`, after the Source languages were `before`: who, then what is
// translated from now on. One Phone brings at most one language and takes at most one.
function noteOf(before: readonly string[], message: SessionLanguages, language: string): string {
  const name = nameOf(language);
  // No Phone is told that it left itself.
  if (message.change === "left") {
    return `Someone who spoke ${name} left, so it is no longer translated.`;
  }
  const [who, speaks] = message.yours ? ["You", "speak"] : ["Someone", "speaks"];
  const why = message.change === "joined" ? `${who} joined, speaking ${name}.` : `${who} now ${speaks} ${name}.`;
  const gone = before.find((code) => !message.spoken.includes(code));
  // Not every language a Phone reads in is one the session hears.
  const comes = message.spoken.includes(language) && !before.includes(language) ? " It is now translated." : "";
  return `${why}${comes}${gone === undefined ? "" : ` ${nameOf(gone)} is no longer translated.`}`;
}

/** @public The conversation `place` shows, of a live session or an ended one; null until it has come whole. */
export function conversationOn(place: Place): ConversationPart | null {
  switch (place.kind) {
    case "in_session":
    case "session_ended":
      return place.conversation?.caughtUp ? place.conversation : null;
    case "start":
    case "starting_up":
    case "joining":
      return null;
  }
}

/** What Voicewell says in a session no one has spoken in yet; null once there are Bubbles. */
export function listeningLine({ bubbles }: ConversationPart): string | null {
  return bubbles.length === 0 ? "Listening. Captions show here as people speak." : null;
}

/** One item of a session's feed. A Bubble `opensRun`, showing its Voice's circle and name, unless one of the same Voice is
 * right before it. */
type FeedEntry =
  | { readonly kind: "bubble"; readonly bubble: BubbleShown; readonly opensRun: boolean }
  | { readonly kind: "note"; readonly text: string };

/** What a Bubble shows, all in its words but where it says otherwise. */
export interface BubbleShown {
  readonly id: number;
  // Null for one with no voice yet.
  readonly voice: VoiceShown | null;
  // Its words in the Target language: its Final words, then its Partial words, leaving out a run with none. Each run says
  // which of its words, by their place, a correction just changed.
  readonly runs: readonly {
    readonly kind: "final" | "partial";
    readonly words: readonly string[];
    readonly corrected: readonly number[];
  }[];
  // The Speaking cue, after its words, while more may come.
  readonly cue: string | null;
  // The words heard behind its translation, small beneath it; null for a Bubble read as heard.
  readonly beneath: string | null;
  // That no Phone speaks its language, so it shows as heard.
  readonly notTranslated: string | null;
}

/** Who said a Bubble. */
export interface VoiceShown {
  // Its Voice name, else "Voice" and its number.
  readonly name: string;
  // Its name's first letter, null while it has none.
  readonly letter: string | null;
  // Its Speaker colour, from 1.
  readonly colour: number;
  // Whether a correction just moved the Bubble to it.
  readonly corrected: boolean;
}

/** @public The conversation's feed, in order: each Bubble, and each note after the Bubbles before it. */
export function feedShown(conversation: ConversationPart): readonly FeedEntry[] {
  const feed: FeedEntry[] = [];
  const unshown = [...conversation.notes];
  let before: Bubble | null = null;
  for (const bubble of conversation.bubbles) {
    for (let note = unshown[0]; note !== undefined && note.after < bubble.id; note = unshown[0]) {
      feed.push({ kind: "note", text: note.text });
      unshown.shift();
      before = null;
    }
    feed.push({ kind: "bubble", bubble: bubbleShown(conversation, bubble), opensRun: before?.voice !== bubble.voice });
    before = bubble;
  }
  return [...feed, ...unshown.map(({ text }) => ({ kind: "note", text }) as const)];
}

function bubbleShown({ names, justCorrected }: ConversationPart, bubble: Bubble): BubbleShown {
  const { id, voice, translated, spoken, heard } = bubble;
  const change = justCorrected.get(id)?.change;
  // A word stays marked only while it shows where it did. One that has taken its place, as its translation does, isn't the
  // correction's.
  const run = (kind: "final" | "partial", words: readonly string[], from: number) => ({
    kind,
    words,
    corrected: words.flatMap((word, at) =>
      change?.kind === "words" && change.words.get(from + at) === word ? [at] : [],
    ),
  });
  return {
    id,
    voice: voice === 0 ? null : voiceShown(names.get(voice), voice, change?.kind === "voice"),
    runs: [run("final", translated, 0), run("partial", spoken, translated.length)].filter(
      ({ words }) => words.length > 0,
    ),
    cue: bubble.speaking ? "• • •" : null,
    beneath: heard.length === 0 ? null : heard.join(" "),
    notTranslated: bubble.not_translated ? "This isn't translated." : null,
  };
}

// How many Speaker colours there are; past this many Voices they repeat, and the Voice names tell people apart.
const SPEAKER_COLOURS = 6;

function voiceShown(named: string | undefined, voice: number, corrected: boolean): VoiceShown {
  const first = named === undefined ? undefined : [...new Intl.Segmenter().segment(named)][0];
  return {
    name: named ?? `Voice ${voice}`,
    letter: first?.segment.toLocaleUpperCase() ?? null,
    colour: ((voice - 1) % SPEAKER_COLOURS) + 1,
    corrected,
  };
}

// What the correction numbered `correction` changed of a Bubble.
type JustCorrected = { readonly correction: number; readonly change: Change };

// What a correction changed of a Bubble: its Voice; or else the `words` it changed, each by its place among the
// Bubble's translated then Partial words.
type Change = { readonly kind: "voice" } | { readonly kind: "words"; readonly words: ReadonlyMap<number, string> };

// What changed from `before` to `after`: the Voice, else the words that are new, not those that only moved along. Null for
// nothing.
function changeMade(before: Bubble, after: Bubble): Change | null {
  if (before.voice !== after.voice) {
    return { kind: "voice" };
  }
  const was = [...before.translated, ...before.spoken];
  const now = [...after.translated, ...after.spoken];
  const kept = Array.from({ length: was.length + 1 }, () => new Array<number>(now.length + 1).fill(0));
  for (let i = was.length - 1; i >= 0; i--) {
    for (let j = now.length - 1; j >= 0; j--) {
      kept[i]![j] = was[i] === now[j] ? kept[i + 1]![j + 1]! + 1 : Math.max(kept[i + 1]![j]!, kept[i]![j + 1]!);
    }
  }
  const words = new Map<number, string>();
  for (let i = 0, j = 0; j < now.length; ) {
    if (i < was.length && was[i] === now[j]) {
      i++;
      j++;
    } else if (i < was.length && kept[i + 1]![j]! >= kept[i]![j + 1]!) {
      i++;
    } else {
      words.set(j, now[j]!);
      j++;
    }
  }
  return words.size === 0 ? null : { kind: "words", words };
}

// The card naming whoever said a Bubble: the Voice, and the Voice name it has by now, or "" for none.
interface NamingShown extends Naming {
  readonly voice: number;
  readonly name: string;
}

/** @public The card over `place`; null while it is shut, as once its Bubble or the session is gone, or a correction has
 * taken the voice from that Bubble. */
export function namingShown(place: Place): NamingShown | null {
  if (place.kind !== "in_session" || place.conversation.naming === null) {
    return null;
  }
  const { naming, names } = place.conversation;
  const voice = voiced(place.conversation, naming.bubble)?.voice;
  return voice === undefined ? null : { ...naming, voice, name: names.get(voice) ?? "" };
}

// The Bubble `id`, if a Voice is known to have said it.
function voiced({ bubbles }: ConversationPart, id: number): Bubble | undefined {
  return bubbles.find((bubble) => bubble.id === id && bubble.voice !== 0);
}
