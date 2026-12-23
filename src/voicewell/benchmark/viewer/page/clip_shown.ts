// What the Viewer shows of one Clip at any moment, with no drawing in it: each Phone's place, the timeline of what was
// said, shown and done inside, what is near the playhead, who is who, and its scores.
import { type Place, placesShown } from "../../../../../phone_page/page/src/shown_elsewhere";
import { recordingAt, sessionAt } from "./session_clock";
import type {
  Lane,
  ScoredMetric,
  ScoredRow,
  TraceEntry,
  Turn,
  ViewerClip,
  ViewerPhone,
  WrongWord,
} from "./viewer_file";

// A Clip as the Viewer shows it: worked out once, then asked at each moment.
export interface ClipShown {
  // The Phone page's place on the Phone numbered `phone`, Phone 1 first, at the session's moment `session`.
  readonly placeAt: (phone: number, session: number) => Place;
  // The Phone page's place on the reader Phone, reading in the run's Target language, at the session's moment
  // `session`.
  readonly readerAt: (session: number) => Place;
  // The session's end, the same whichever Phone is viewed: the last moment any Phone received a message, such as the
  // Voice names given at the end, or the Trace kept one.
  readonly end: number;
  // The timeline's rows as the Phone named `phone` is viewed.
  readonly timeline: (phone: string) => ClipTimeline;
  // The current-time panel as the Phone named `phone` is viewed, at the Reference's second `at`.
  readonly currentTime: (phone: string, at: number) => CurrentTimeShown;
  // The Reference's second at the session's moment `session`, the timeline's clock, and back.
  readonly toReference: (session: number) => number;
  readonly fromReference: (at: number) => number;
  // Every real speaker, in one order wherever they show, so each keeps one colour.
  readonly speakers: readonly string[];
}

export function clipShown(clip: ViewerClip): ClipShown {
  const timelines = new Map<string, ClipTimeline>();
  const timeline = (phone: string) => {
    const made = timelines.get(phone) ?? timelineOf(clip, phone);
    timelines.set(phone, made);
    return made;
  };
  const shown = clip.phones.map((phone) => placesShown(phone.received, false));
  const nothingSent = placesShown([], false);
  const reader = placesShown(clip.reader, false);
  return {
    placeAt: (phone, session) => (shown[phone] ?? nothingSent)(session),
    readerAt: reader,
    timeline,
    currentTime: (phone, at) => currentTimePanelOf(timeline(phone), insideOf(clip, phone), at),
    toReference: (session) => onReference(clip, session),
    speakers: [...new Set([...clip.reference, ...clip.who_is_who].map(({ speaker }) => speaker))],
    fromReference: (at) => sessionAt(clip.phones[0] as ViewerPhone, at),
    end: Math.max(
      0,
      ...clip.trace.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
  };
}

// Each real speaker, those most shown first, with the voices they were shown under; and how many weren't one voice.
export function whoIsWho(clip: ViewerClip): {
  readonly summary: string;
  readonly people: readonly {
    readonly speaker: string;
    readonly voices: readonly string[];
    readonly verdict: string;
    readonly oneVoice: boolean;
  }[];
} {
  const numbered = (voice: string) => Number(voice.split(" ").at(-1));
  const people = [...clip.who_is_who]
    .sort((one, other) => other.words_shown - one.words_shown)
    .map(({ speaker, voices, words_shown }) => ({
      speaker,
      voices: [...voices].sort((one, other) => numbered(one) - numbered(other)).map(named),
      verdict:
        voices.length === 1
          ? "✓"
          : voices.length > 1
            ? `split ×${voices.length}`
            : words_shown === 0
              ? "never shown"
              : "only under others",
      oneVoice: voices.length === 1,
    }));
  const notOne = people.filter(({ oneVoice }) => !oneVoice).length;
  return {
    summary: `${people.length} ${people.length === 1 ? "person" : "people"} · ${notOne === 0 ? "each one voice" : `${notOne} not one voice`}`,
    people,
  };
}

// A Clip's scores: its rows' headings; and each Metric, what it means, and its figures in each row, in row order.
export function scoresShown(clip: ViewerClip): {
  readonly rows: readonly string[];
  readonly metrics: readonly { readonly name: string; readonly meaning: string; readonly byRow: readonly string[] }[];
} {
  const said = (row: ScoredRow, metric: number) =>
    (row.metrics[metric] as ScoredMetric).figures.map(({ name, value }) => `${name} ${value}`).join(", ");
  return {
    rows: clip.scores.map(({ row }) => row.charAt(0).toUpperCase() + row.slice(1)),
    // Every row holds the same Metrics in the same order.
    metrics: (clip.scores[0] as ScoredRow).metrics.map(({ name, meaning }, metric) => ({
      name,
      meaning,
      byRow: clip.scores.map((row) => said(row, metric)),
    })),
  };
}

// A word of the Reference as said, with what became of it, or null when shown right, and that said for a hover;
// and, for a substitution, what was shown instead.
export interface SaidWord {
  readonly text: string;
  readonly fate: WrongWord["kind"] | null;
  readonly told: string;
  readonly instead: string;
}

// A block of a timeline row, on the Reference's clock: known by `key`, from and to, in the row's `layer`, 0
// at the top, so no block is drawn over another; and the moment a click on it goes to.
export interface Block {
  readonly key: string;
  readonly from: number;
  readonly to: number;
  readonly layer: number;
  readonly goTo: number;
}

// A row of the timeline: its blocks, and how many layers they take.
export interface Row<Kind extends Block> {
  readonly blocks: readonly Kind[];
  readonly layers: number;
}

// A line on the phone, under its Voice as the phone names it, such as V2, and that voice's speaker, if any.
export interface ShownBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  readonly words: string;
  // Its wait to appear said in full, and whether no word of it was shown right.
  readonly wait: { readonly text: string; readonly unshown: boolean };
  // Whether its voice is one speaker's while another said its words, and that said.
  readonly givenToOther: boolean;
  readonly mismatch: string | null;
}

// A turn given to a Voice, as the voice is named, or "new voice", and that voice's speaker, if any.
export interface TurnGivenToVoiceBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  // Whether its voice is no one's yet, and whether it is one speaker's while another said the turn.
  readonly unsettled: boolean;
  readonly givenToOther: boolean;
}

// A drift flag the Trace kept, at its instant on the Reference: the Voice the Local speaker's recent speech sounded
// like, named short, or "no known voice".
export interface DriftFlagMark {
  readonly key: string;
  readonly at: number;
  readonly soundsLike: string;
}

// A spot the word scorer made final, on every Phone: each candidate for what was said there, likeliest first, its word
// or null for nothing said here, its chance, and whether it is the one shown.
export interface SpotBlock extends Block {
  readonly candidates: readonly { readonly word: string | null; readonly chance: number; readonly isShown: boolean }[];
}

// The timeline as one Phone is viewed: Said, each turn of the Reference with its words' fates; On the phone,
// each line from when it appeared; Heard, each Live line the Phone heard; Words, each spot made final on any Phone; and
// Who said it, each turn given to a voice, and each drift flag, only watched.
export interface ClipTimeline {
  readonly said: Row<Block & { readonly speaker: string; readonly words: readonly SaidWord[] }>;
  readonly shown: Row<ShownBlock>;
  readonly heard: Row<Block & { readonly words: string }>;
  readonly words: Row<SpotBlock>;
  readonly turnsGivenToVoices: Row<TurnGivenToVoiceBlock>;
  readonly driftFlags: readonly DriftFlagMark[];
}

// A voice as the timeline names it, short: V2 for Voice 2, #3 for voice #3 not shown yet.
const named = (voice: string) => voice.replace(/^voice #(\d+)(.*), not shown yet$/, "#$1$2").replace(/^[Vv]oice /, "V");

// The real speaker whose words most of a voice's shown right were, if any.
function speakerOf(clip: ViewerClip, voice: string): string | undefined {
  return clip.who_is_who.find(({ voices }) => voices.some((each) => each.toLowerCase() === voice.toLowerCase()))
    ?.speaker;
}

// The real speaker who said what was given to `speaker`'s voice from `from` to `to`, when someone else did, else null.
function givenTo(clip: ViewerClip, speaker: string | undefined, from: number, to: number): string | null {
  const talker = speakerOver(clip, from, to);
  return speaker !== undefined && talker !== undefined && talker !== speaker ? talker : null;
}

// The real speaker talking most from `from` to `to`, the first of any as much, if anyone.
function speakerOver(clip: ViewerClip, from: number, to: number): string | undefined {
  let most = 0;
  let speaker: string | undefined;
  for (const turn of clip.reference) {
    const overlap = Math.min(turn.end_s, to) - Math.max(turn.start_s, from);
    if (overlap > most) {
      most = overlap;
      speaker = turn.speaker;
    }
  }
  return speaker;
}

// Each Reference turn's words, as `turn` numbers them, with what became of each.
function saidWords(clip: ViewerClip, turn: number): readonly SaidWord[] {
  return (clip.reference[turn] as Turn).words.map((word) => {
    const wrong = clip.wrong_words.find((each) => each.turn === turn && each.start_s === word.start_s);
    const told =
      wrong === undefined
        ? ""
        : wrong.kind === "deletion"
          ? "deleted"
          : wrong.kind === "substitution"
            ? `shown as "${wrong.shown}"`
            : `shown as ${wrong.voice}'s`;
    return {
      text: word.text,
      fate: wrong?.kind ?? null,
      told,
      instead: wrong?.kind === "substitution" ? wrong.shown : "",
    };
  });
}

// `spans` given layers in order: each the first layer free by its start, none shorter than `least` seconds.
function layered<Span extends Omit<Block, "layer">>(
  spans: readonly Span[],
  least: number,
): Row<Span & { readonly layer: number }> {
  const ends: number[] = [];
  const layers = new Map<Span, number>();
  for (const span of [...spans].sort((one, other) => one.from - other.from)) {
    const free = ends.findIndex((end) => end <= span.from);
    const layer = free < 0 ? ends.length : free;
    ends[layer] = Math.max(span.to, span.from + least);
    layers.set(span, layer);
  }
  return {
    blocks: spans.map((span) => ({ ...span, layer: layers.get(span) as number })),
    layers: Math.max(1, ends.length),
  };
}

// A click lands this far inside a block, in seconds, as the two clocks round apart by less.
const INSIDE = 0.02;

// The viewed Phone's own, or the whole session's.
const isViewed = (each: { readonly phone: string | null }, phone: string) =>
  each.phone === null || each.phone === phone;

// The Reference's second at the session's moment `session`: the Reference is timed on the first Phone's Recording.
function onReference(clip: ViewerClip, session: number): number {
  return recordingAt(clip.phones[0] as ViewerPhone, session);
}

// What the Trace kept of the Phone named `phone` or the whole session, each at its second of the Reference.
function insideOf(clip: ViewerClip, phone: string): readonly { readonly moment: TraceEntry; readonly at: number }[] {
  return clip.trace
    .filter((moment) => isViewed(moment, phone))
    .map((moment) => ({ moment, at: onReference(clip, moment.at) }));
}

function timelineOf(clip: ViewerClip, phone: string): ClipTimeline {
  const inside = insideOf(clip, phone);
  const lines = new Map<number, (typeof inside)[number][]>();
  for (const each of inside) {
    if (each.moment.live_line != null) {
      lines.set(each.moment.live_line, [...(lines.get(each.moment.live_line) ?? []), each]);
    }
  }
  return {
    said: layered(
      clip.reference.map((turn, index) => ({
        key: `said ${index}`,
        from: turn.start_s,
        to: turn.end_s,
        goTo: turn.start_s + INSIDE,
        speaker: turn.speaker,
        words: saidWords(clip, index),
      })),
      0,
    ),
    shown: layered(
      clip.lines.map((line, index): Omit<ShownBlock, "layer"> => {
        // On screen from its words said, moved by its wait to first appear; none shown right, as said.
        const wait = line.latency_s ?? 0;
        const speaker = speakerOf(clip, line.voice);
        const voice = named(line.voice);
        const talker = givenTo(clip, speaker, line.start_s, line.end_s);
        return {
          key: `line ${index}`,
          from: line.start_s + wait,
          to: line.end_s + wait,
          goTo: line.start_s + wait + INSIDE,
          voice,
          speaker,
          words: line.words,
          wait: {
            text:
              line.latency_s === null
                ? "no word of it shown right"
                : `appeared ${line.latency_s.toFixed(1)} s after it was said`,
            unshown: line.latency_s === null,
          },
          givenToOther: talker !== null,
          mismatch: talker === null ? null : `${voice} is ${speaker}, but ${talker} said it`,
        };
      }),
      LEAST_BLOCK,
    ),
    heard: layered(
      [...lines].map(([line, heard]) => {
        const [first, last] = [heard[0], heard.at(-1)] as [(typeof heard)[number], (typeof heard)[number]];
        return { key: heardKey(line), from: first.at, to: last.at, goTo: first.at + INSIDE, words: last.moment.label };
      }),
      LEAST_BLOCK,
    ),
    words: layered(
      clip.trace.flatMap((moment) => {
        if (moment.weighed == null) {
          return [];
        }
        const { start, end, candidates } = moment.weighed;
        const at = onReference(clip, moment.at);
        return [
          {
            key: insideKey(moment),
            from: onReference(clip, start),
            to: onReference(clip, end),
            goTo: at,
            candidates: candidates.map(({ word, chance }, place) => ({ word, chance, isShown: place === 0 })),
          },
        ];
      }),
      0,
    ),
    turnsGivenToVoices: layered(
      inside.flatMap(({ moment, at }) => {
        if (moment.given === null) {
          return [];
        }
        const { start, end, voice } = moment.given;
        const turn = { from: onReference(clip, start), to: onReference(clip, end) };
        const speaker = voice === null ? undefined : speakerOf(clip, voice);
        return [
          {
            key: insideKey(moment),
            ...turn,
            goTo: at,
            voice: voice === null ? "new voice" : named(voice),
            speaker,
            unsettled: speaker === undefined,
            givenToOther: givenTo(clip, speaker, turn.from, turn.to) !== null,
          },
        ];
      }),
      LEAST_BLOCK,
    ),
    driftFlags: inside.flatMap(({ moment, at }) =>
      moment.drift == null
        ? []
        : [
            {
              key: insideKey(moment),
              at,
              soundsLike: moment.drift.sounds_like === null ? "no known voice" : named(moment.drift.sounds_like),
            },
          ],
    ),
  };
}

// The key of a Heard block, the Live line numbered `line`.
const heardKey = (line: number) => `heard ${line}`;
// The key of a Trace moment: its time, lane, label and explanation, as two can share a time and a label.
const insideKey = (moment: TraceEntry) => `inside ${moment.at} ${moment.lane} ${moment.label} ${moment.explanation}`;

// The least a block of what was shown or heard is given, in seconds, so a moment still takes room. Guessed.
const LEAST_BLOCK = 0.3;

// The current-time panel at a moment: each turn being said; each line just shown on the phone, its wait to appear said and
// whether slow, and, when its voice is another speaker's, that said; and each Trace moment near it, in time order.
// Each is lit while any block keyed `litBy` is selected.
export interface CurrentTimeShown {
  readonly saying: readonly {
    readonly speaker: string;
    readonly words: readonly SaidWord[];
    readonly litBy: readonly string[];
  }[];
  readonly showing: readonly {
    readonly voice: string;
    readonly speaker: string | undefined;
    readonly words: string;
    readonly wait: { readonly text: string; readonly unshown: boolean };
    readonly mismatch: string | null;
    readonly litBy: readonly string[];
  }[];
  readonly inside: readonly {
    readonly at: number;
    readonly lane: Lane;
    readonly label: string;
    readonly explanation: string;
    readonly coming: boolean;
    readonly goTo: number;
    readonly litBy: readonly string[];
  }[];
}

// Slack either side of a turn, in seconds, as the clocks round apart; and how long a line stays just shown after it
// ends. Guessed.
const SAYING_SLACK = 0.05;
const JUST_SHOWN = 1;
// How near the playhead, in seconds, a Trace moment is told in the current-time panel. Guessed.
export const INSIDE_NEAR = 2;

function currentTimePanelOf(timeline: ClipTimeline, inside: ReturnType<typeof insideOf>, at: number): CurrentTimeShown {
  return {
    saying: timeline.said.blocks
      .filter(({ from, to }) => from - SAYING_SLACK <= at && at <= to + SAYING_SLACK)
      .map(({ key, speaker, words }) => ({ speaker, words, litBy: [key] })),
    showing: timeline.shown.blocks
      .filter(({ from, to }) => from - SAYING_SLACK <= at && at <= to + JUST_SHOWN)
      .map(({ key, voice, speaker, words, wait, mismatch }) => ({
        voice,
        speaker,
        words,
        wait,
        mismatch,
        litBy: [key],
      })),
    inside: inside
      .filter((each) => Math.abs(each.at - at) <= INSIDE_NEAR)
      .sort((one, other) => one.at - other.at)
      .map(({ moment, at: when }) => ({
        at: when,
        lane: moment.lane,
        label: moment.live_line == null ? moment.label : `“${moment.label}”`,
        explanation: moment.explanation,
        coming: when > at,
        goTo: when,
        litBy: moment.live_line == null ? [insideKey(moment)] : [insideKey(moment), heardKey(moment.live_line)],
      })),
  };
}
