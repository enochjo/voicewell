import { type Place, placesShown } from "../../../../../phone_page/page/src/shown_elsewhere";
import { recordingAt, sessionAt } from "./session_clock";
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
  readonly placeAt: (phone: ViewerPhone, session: number) => Place;
  readonly readerAt: (session: number) => Place;
  readonly end: number;
  readonly timeline: (phone: string) => ClipTimeline;
  readonly currentTime: (phone: string, at: number) => CurrentTimeShown;
  readonly toReference: (session: number) => number;
  readonly fromReference: (at: number) => number;
  readonly speakers: readonly string[];
}

export function clipShown(clip: ViewedClip): ClipShown {
  const timelines = new Map<string, ClipTimeline>();
  const timeline = (phone: string) => {
    const made = timelines.get(phone) ?? timelineOf(clip, phone);
    timelines.set(phone, made);
    return made;
  };
  const shown = new Map(clip.phones.map((phone) => [phone, placesShown(phone.received)]));
  const nothingSent = placesShown([]);
  const reader = placesShown(clip.reader);
  return {
    placeAt: (phone, session) => (shown.get(phone) ?? nothingSent)(session),
    readerAt: reader,
    timeline,
    currentTime: (phone, at) => currentTimePanelOf(timeline(phone), insideOf(clip, phone), at),
    toReference: (session) => onReference(clip, session),
    speakers: [...new Set([...clip.reference, ...clip.score.who_is_who].map(({ speaker }) => speaker))],
    fromReference: (at) => sessionAt(clip.phones[0], at),
    end: Math.max(
      0,
      ...clip.moments.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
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
  readonly fate: WrongWord["by"] | null;
  readonly told: string;
  readonly instead: string;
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
  readonly givenToOther: boolean;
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
      fate: wrong?.by ?? null,
      told: wrong === undefined ? "" : toldOf(wrong),
      instead: wrong?.by === "substitution" ? wrong.shown : "",
    };
  });
}

function toldOf({ by, shown, voice }: WrongWord): string {
  return errorKinds[by].word.told.replace("{shown}", shown).replace("{voice}", `voice ${voice}`);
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

const isViewed = (each: { readonly phone: string | null }, phone: string) =>
  each.phone === null || each.phone === phone;

function onReference(clip: ViewedClip, session: number): number {
  return recordingAt(clip.phones[0], session);
}

interface Inside {
  readonly moment: Moment;
  readonly at: number;
}

function insideOf(clip: ViewedClip, phone: string): readonly Inside[] {
  return clip.moments
    .filter((moment) => isViewed(moment, phone))
    .map((moment) => ({ moment, at: onReference(clip, moment.at) }));
}

function timelineOf(clip: ViewedClip, phone: string): ClipTimeline {
  const inside = insideOf(clip, phone);
  const lines = new Map<number, { readonly first: Inside; readonly last: Inside }>();
  for (const each of inside) {
    const { drawn } = each.moment;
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
          givenToOther: talker !== null,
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
        words: last.moment.label,
      })),
      LEAST_BLOCK,
    ),
    words: layered(
      clip.moments.flatMap((moment) => {
        if (moment.drawn?.kind !== "spot_weighed") {
          return [];
        }
        const { start, end, candidates } = moment.drawn;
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
        if (moment.drawn?.kind !== "turn_given") {
          return [];
        }
        const { start, end, voice } = moment.drawn;
        const turn = { from: onReference(clip, start), to: onReference(clip, end) };
        const speaker = speakerOf(clip, voice.number);
        return [
          {
            key: insideKey(moment),
            ...turn,
            goTo: at,
            voice: namedThen(voice),
            speaker,
            unsettled: speaker === undefined,
            givenToOther: givenTo(clip, speaker, turn.from, turn.to) !== null,
          },
        ];
      }),
      LEAST_BLOCK,
    ),
    driftFlags: inside.flatMap(({ moment, at }) => {
      if (moment.drawn?.kind !== "speaker_drifted") {
        return [];
      }
      const { sounds_like } = moment.drawn;
      return [
        { key: insideKey(moment), at, soundsLike: sounds_like === null ? "no known voice" : namedThen(sounds_like) },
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
    readonly goTo: number;
    readonly litBy: readonly [string, ...string[]];
  }[];
}

const SAYING_SLACK = 0.05;
const JUST_SHOWN = 1;
export const INSIDE_NEAR = 2;

function currentTimePanelOf(timeline: ClipTimeline, inside: readonly Inside[], at: number): CurrentTimeShown {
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
      .map(({ moment, at: when }) => {
        const line = moment.drawn?.kind === "line_grown" ? moment.drawn.line : null;
        return {
          at: when,
          lane: moment.lane,
          label: line === null ? moment.label : `“${moment.label}”`,
          explanation: moment.explanation,
          coming: when > at,
          goTo: when,
          litBy: line === null ? [insideKey(moment)] : [insideKey(moment), heardKey(line)],
        };
      }),
  };
}
