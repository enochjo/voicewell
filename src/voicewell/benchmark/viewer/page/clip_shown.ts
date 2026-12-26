import { type ConversationShown, conversationsShown } from "../../../../../phone_page/page/src/shown_elsewhere";
import type { ViewedClip } from "./viewed_run";
import {
  errorKinds,
  type Lane,
  type Moment,
  type ScoredMetric,
  type Turn,
  type ViewerClip,
  type ViewerPhone,
  type VoiceThen,
  type WrongWord,
} from "./viewer_file";

export interface ClipShown {
  readonly conversationAt: (phone: ViewerPhone, session: number) => ConversationShown | null;
  readonly readerAt: (session: number) => ConversationShown | null;
  readonly end: number;
  readonly timeline: (phone: string) => ClipTimeline;
  readonly currentTime: (phone: string, at: number) => CurrentTimeShown;
  readonly speakers: readonly string[];
}

export function clipShown(clip: ViewedClip): ClipShown {
  const timeline = madeOnce((phone: string) => timelineOf(clip, phone));
  const conversationsOn = madeOnce((phone: ViewerPhone) => conversationsShown(phone.received));
  return {
    conversationAt: (phone, session) => conversationsOn(phone)(session),
    readerAt: conversationsShown(clip.reader),
    timeline,
    currentTime: (phone, at) => currentTimePanelOf(timeline(phone), insideOf(clip, phone), at),
    speakers: [...new Set(clip.reference.map(({ speaker }) => speaker))],
    end: Math.max(
      0,
      ...clip.moments.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
  };
}

function madeOnce<Of, Made>(make: (of: Of) => Made): (of: Of) => Made {
  const kept = new Map<Of, Made>();
  return (of) => {
    const made = kept.get(of) ?? make(of);
    kept.set(of, made);
    return made;
  };
}

export function whoIsWho(clip: ViewerClip): {
  readonly summary: string;
  readonly people: readonly {
    readonly speaker: string;
    readonly voices: readonly string[];
    readonly verdict: string;
    readonly oneVoice: boolean;
  }[];
} {
  const people = [...clip.score.who_is_who]
    .sort((one, other) => other.words_shown - one.words_shown)
    .map(({ speaker, voices, words_shown }) => ({
      speaker,
      voices: [...voices].sort((one, other) => one - other).map(named),
      verdict: verdictOn(voices.length, words_shown),
      oneVoice: voices.length === 1,
    }));
  const notOne = people.filter(({ oneVoice }) => !oneVoice).length;
  return {
    summary: `${people.length} ${people.length === 1 ? "person" : "people"} · ${notOne === 0 ? "each one voice" : `${notOne} not one voice`}`,
    people,
  };
}

function verdictOn(voices: number, wordsShown: number): string {
  const unheard = wordsShown === 0 ? "never shown" : "only under others";
  const heard = voices === 1 ? "✓" : `split ×${voices}`;
  return voices === 0 ? unheard : heard;
}

export function figuresSaid(metric: ScoredMetric): string {
  return metric.figures.map(({ name, value }) => `${name} ${value}`).join(", ");
}

export interface SaidWord {
  readonly saidAt: number;
  readonly text: string;
  readonly wrong: { readonly by: WrongWord["by"]; readonly told: string; readonly instead: string | null } | null;
}

export interface Block {
  readonly key: string;
  readonly from: number;
  readonly to: number;
  readonly layer: number;
  readonly goTo: number;
}

export interface Row<Kind extends Block> {
  readonly blocks: readonly Kind[];
  readonly layers: number;
}

interface ShownBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  readonly words: string;
  readonly wait: { readonly text: string; readonly unshown: boolean };
  readonly mismatch: string | null;
}

interface TurnGivenToVoiceBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  readonly unsettled: boolean;
  readonly givenToOther: boolean;
}

interface DriftFlagMark {
  readonly key: string;
  readonly at: number;
  readonly soundsLike: string;
}

export interface SpotBlock extends Block {
  readonly candidates: readonly { readonly word: string | null; readonly chance: number; readonly isShown: boolean }[];
}

export interface ClipTimeline {
  readonly said: Row<Block & { readonly speaker: string; readonly words: readonly SaidWord[] }>;
  readonly shown: Row<ShownBlock>;
  readonly heard: Row<Block & { readonly words: string }>;
  readonly words: Row<SpotBlock>;
  readonly turnsGivenToVoices: Row<TurnGivenToVoiceBlock>;
  readonly driftFlags: readonly DriftFlagMark[];
}

const named = (voice: number) => `V${voice}`;
const namedThen = ({ number, made, name }: VoiceThen) =>
  number === null ? `#${made}${name === null ? "" : ` ("${name}")`}` : named(number);

function speakerOf(clip: ViewerClip, voice: number | null): string | undefined {
  return voice === null ? undefined : clip.score.who_is_who.find(({ voices }) => voices.includes(voice))?.speaker;
}

function givenTo(clip: ViewerClip, speaker: string | undefined, from: number, to: number): string | null {
  const talker = speakerOver(clip, from, to);
  return speaker !== undefined && talker !== undefined && talker !== speaker ? talker : null;
}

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

function saidWords(turn: Turn, wrongWords: readonly WrongWord[]): readonly SaidWord[] {
  return turn.words.map((word) => {
    const wrong = wrongWords.find(({ start_s }) => start_s === word.start_s);
    return {
      saidAt: word.start_s,
      text: word.text,
      wrong: wrong === undefined ? null : wrongSaid(wrong),
    };
  });
}

function wrongSaid({ by, shown, voice }: WrongWord): SaidWord["wrong"] {
  const told = errorKinds[by].word.told.replace("{shown}", shown).replace("{voice}", `voice ${voice}`);
  return { by, told, instead: by === "substitution" ? shown : null };
}

function layered<Span extends Omit<Block, "layer">>(
  spans: readonly Span[],
  least: number,
): Row<Span & { readonly layer: number }> {
  const ends: number[] = [];
  const blocks = spans.map((span) => ({ ...span, layer: 0 }));
  for (const block of [...blocks].sort((one, other) => one.from - other.from)) {
    const free = ends.findIndex((end) => end <= block.from);
    block.layer = free < 0 ? ends.length : free;
    ends[block.layer] = Math.max(block.to, block.from + least);
  }
  return { blocks, layers: Math.max(1, ends.length) };
}

const INSIDE = 0.02;

function insideOf(clip: ViewedClip, phone: string): readonly Moment[] {
  return clip.moments.filter((moment) => moment.phone === null || moment.phone === phone);
}

function timelineOf(clip: ViewedClip, phone: string): ClipTimeline {
  const inside = insideOf(clip, phone);
  const lines = new Map<number, { readonly first: Moment; readonly last: Moment }>();
  for (const each of inside) {
    const { drawn } = each;
    if (drawn?.kind === "line_grown") {
      lines.set(drawn.line, { first: lines.get(drawn.line)?.first ?? each, last: each });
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
        words: saidWords(
          turn,
          clip.score.said_wrong.filter((wrong) => wrong.turn === index),
        ),
      })),
      0,
    ),
    shown: layered(
      clip.score.lines.map((line, index): Omit<ShownBlock, "layer"> => {
        const wait = line.appeared_after_s ?? 0;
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
              line.appeared_after_s === null
                ? "no word of it shown right"
                : `appeared ${line.appeared_after_s.toFixed(1)} s after it was said`,
            unshown: line.appeared_after_s === null,
          },
          mismatch: talker === null ? null : `${voice} is ${speaker}, but ${talker} said it`,
        };
      }),
      LEAST_BLOCK,
    ),
    heard: layered(
      [...lines].map(([line, { first, last }]) => ({
        key: heardKey(line),
        from: first.at,
        to: last.at,
        goTo: first.at + INSIDE,
        words: last.label,
      })),
      LEAST_BLOCK,
    ),
    words: layered(
      clip.moments.flatMap((moment) => {
        if (moment.drawn?.kind !== "spot_weighed") {
          return [];
        }
        const { start, end, candidates } = moment.drawn;
        return [
          {
            key: insideKey(moment),
            from: start,
            to: end,
            goTo: moment.at,
            candidates: candidates.map(({ word, chance }, place) => ({ word, chance, isShown: place === 0 })),
          },
        ];
      }),
      0,
    ),
    turnsGivenToVoices: layered(
      inside.flatMap((moment) => {
        if (moment.drawn?.kind !== "turn_given") {
          return [];
        }
        const { start, end, voice } = moment.drawn;
        const speaker = speakerOf(clip, voice.number);
        return [
          {
            key: insideKey(moment),
            from: start,
            to: end,
            goTo: moment.at,
            voice: namedThen(voice),
            speaker,
            unsettled: speaker === undefined,
            givenToOther: givenTo(clip, speaker, start, end) !== null,
          },
        ];
      }),
      LEAST_BLOCK,
    ),
    driftFlags: inside.flatMap((moment) => {
      if (moment.drawn?.kind !== "speaker_drifted") {
        return [];
      }
      const { sounds_like } = moment.drawn;
      return [
        {
          key: insideKey(moment),
          at: moment.at,
          soundsLike: sounds_like === null ? "no known voice" : namedThen(sounds_like),
        },
      ];
    }),
  };
}

const heardKey = (line: number) => `heard ${line}`;
const insideKey = (moment: Moment) => `inside ${moment.at} ${moment.lane} ${moment.label} ${moment.explanation}`;

const LEAST_BLOCK = 0.3;

export interface CurrentTimeShown {
  readonly saying: readonly {
    readonly speaker: string;
    readonly words: readonly SaidWord[];
    readonly litBy: readonly [string, ...string[]];
  }[];
  readonly showing: readonly {
    readonly voice: string;
    readonly speaker: string | undefined;
    readonly words: string;
    readonly wait: ShownBlock["wait"];
    readonly mismatch: string | null;
    readonly litBy: readonly [string, ...string[]];
  }[];
  readonly inside: readonly {
    readonly at: number;
    readonly lane: Lane;
    readonly label: string;
    readonly explanation: string;
    readonly coming: boolean;
    readonly litBy: readonly [string, ...string[]];
  }[];
}

const SAYING_SLACK = 0.05;
const JUST_SHOWN = 1;
export const INSIDE_NEAR = 2;

function currentTimePanelOf(timeline: ClipTimeline, inside: readonly Moment[], at: number): CurrentTimeShown {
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
      .map((moment) => {
        const line = moment.drawn?.kind === "line_grown" ? moment.drawn.line : null;
        return {
          at: moment.at,
          lane: moment.lane,
          label: line === null ? moment.label : `“${moment.label}”`,
          explanation: moment.explanation,
          coming: moment.at > at,
          litBy: line === null ? [insideKey(moment)] : [insideKey(moment), heardKey(line)],
        };
      }),
  };
}
