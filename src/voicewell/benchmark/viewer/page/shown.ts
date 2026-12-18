// The Viewer's data half: what the Viewer shows of a run, and of a saved Clip at a moment, with no drawing in it, so it
// can be tested without a browser.

import { type Screen, screensShown } from "../../../../../phone_page/src/shown_elsewhere";
import {
  type ErrorFound,
  type FirstSquare,
  type Lane,
  type ScoredMetric,
  type ScoredRow,
  type SentToViewer,
  type ShownFigure,
  type TraceEntry,
  type Turn,
  type ViewerClip,
  type ViewerPhone,
  type WholeRunMark,
  type WrongWord,
} from "./viewer_file";

// A Clip of the run, as the clip picker offers it.
export interface Choice {
  readonly value: string;
  readonly text: string;
  readonly viewed: ViewerClip;
}

// The clip picker: every Clip the run played, as this run played it, a group for each condition; nothing until the run
// arrives.
export function menu(
  viewed: SentToViewer | null,
): readonly { readonly label: string; readonly choices: readonly Choice[] }[] {
  const clips = viewed?.this_run.clips ?? [];
  return [...new Set(clips.map((clip) => clip.condition))].map((condition) => ({
    label: condition,
    choices: clips
      .filter((clip) => clip.condition === condition)
      .map((clip) => ({ value: clip.name, text: clip.name, viewed: clip })),
  }));
}

// The title's ending, naming the run's own benchmark: "in Translation" or "in Diarization".
export function benchmarkTitle(viewed: SentToViewer): string {
  return `in ${viewed.benchmark.charAt(0).toUpperCase()}${viewed.benchmark.slice(1)}`;
}

// The title bar's line under the title: which run, the last run it is compared with, or that there is none, and the
// Config it played.
export function heading(viewed: SentToViewer): string {
  return `Run ${viewed.run} · ${viewed.compared_with} ${viewed.config}`;
}

// A language of the run, by its name in English, as every label on the page names it.
function languageNamed(viewed: SentToViewer, code: string): string {
  return viewed.languages.find((language) => language.code === code)?.name ?? code;
}

// A Translation direction of the run, said plainly, as the Benchmark names it: "English → Korean", or the
// language heard alone.
function directionNamed(viewed: SentToViewer, source: string, target: string | null): string {
  return target === null
    ? languageNamed(viewed, source)
    : `${languageNamed(viewed, source)} → ${languageNamed(viewed, target)}`;
}

// The title row's languages: with one Source language, the run's languages said plainly, such as "Korean → English,
// Spanish", or the language heard; with several, a chip naming each Source language.
export function runLanguages(viewed: SentToViewer): {
  readonly text: string | null;
  readonly chips: readonly string[];
} {
  const [source] = viewed.source_languages;
  if (viewed.source_languages.length !== 1 || source === undefined) {
    return { text: null, chips: viewed.source_languages.map((code) => languageNamed(viewed, code)) };
  }
  const read = viewed.languages.filter(({ code }) => code !== source).map(({ name }) => name);
  return {
    text: [languageNamed(viewed, source), ...(read.length > 0 ? [read.join(", ")] : [])].join(" → "),
    chips: [],
  };
}

// Whether an Error is of this run alone, of both it and the last run, or of the last run alone; or found with no
// last run; in the order listed.
export type Status = ErrorFound["status"];
const STATUSES: readonly Status[] = ["new", "still there", "fixed", "found"];

// An Error as listed: the group it is listed in, its kind; when, at the moment of the Clip it is in; where and when,
// said; and what was said beside what the phone showed, in this run or, for an Error fixed, in the last run.
export interface ShownError {
  readonly error: ErrorFound;
  readonly group: string;
  readonly at: number;
  readonly where: string;
  readonly text: string;
}

// `error` as listed: its moment timed on its Clip's first Phone's Recording, as either run played it; an Error of
// translation's when its translation reached the reader, where it ends.
function listed(viewed: SentToViewer, error: ErrorFound): ShownError {
  const text = `${error.said} → ${shownText((error.status === "fixed" ? error.last_run : error.this_run) ?? "")}`;
  const clip = [...viewed.this_run.clips, ...(viewed.last_run?.clips ?? [])].find(({ name }) => name === error.place);
  const at = sessionAt(
    (clip as ViewerClip).phones[0] as ViewerPhone,
    error.target === null ? error.from_s : error.to_s,
  );
  return { error, group: error.kind, at, where: `${error.place} · ${clock(at)}`, text };
}

// What a run showed in an Error's place, said plainly.
function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

// The Errors column, the run's Errors with a status `showing`: the title bar's counts of every Error by status; and one
// group per kind, the kind with most new first, then most in all, that one alone open at first; new first within each, then by time.
export function errorsShown(
  viewed: SentToViewer,
  showing: ReadonlySet<Status>,
): {
  readonly counts: Readonly<Record<Status, number>>;
  readonly groups: readonly {
    readonly title: string;
    readonly newCount: number;
    readonly open: boolean;
    readonly errors: readonly ShownError[];
  }[];
} {
  const counts = { new: 0, "still there": 0, fixed: 0, found: 0 };
  for (const error of viewed.errors) {
    counts[error.status] += 1;
  }
  const shown = viewed.errors.filter((error) => showing.has(error.status)).map((error) => listed(viewed, error));
  const groups = [...new Set(shown.map(({ group }) => group))]
    .map((title) => {
      const errors = shown
        .filter(({ group }) => group === title)
        .sort(
          (one, other) =>
            STATUSES.indexOf(one.error.status) - STATUSES.indexOf(other.error.status) || one.at - other.at,
        );
      return { title, newCount: errors.filter(({ error }) => error.status === "new").length, errors };
    })
    .sort((one, other) => other.newCount - one.newCount || other.errors.length - one.errors.length);
  return { counts, groups: groups.map((group, place) => ({ ...group, open: place === 0 })) };
}

// What the last run then this one showed in an Error's place, this one's alone with no last run: the line shown,
// or for an Error of translation the translation, named by its Target language.
export function lastAndThisRun(error: ErrorFound, viewed: SentToViewer): readonly (readonly [string, string])[] {
  const compared = viewed.last_run !== null;
  if (error.target !== null) {
    const target = languageNamed(viewed, error.target);
    const read = (translation: string | null) => translation ?? "no Clause said like it";
    const now = [`${target} in this run`, read(error.this_run)] as const;
    return compared ? [[`${target} in the last run`, read(error.last_run)], now] : [now];
  }
  const shown = (line: string | null) => (line === null ? "no such turn played" : shownText(line));
  const now = ["This run", shown(error.this_run)] as const;
  return compared ? [["The last run", shown(error.last_run)], now] : [now];
}

// The slider's ticks over the session to its `end`: each Error with a status `showing` in the Clip named `place`, at
// the percentage of the slider its moment falls, in the order they happened.
export function ticks(
  viewed: SentToViewer,
  place: string,
  showing: ReadonlySet<Status>,
  end: number,
): readonly (ShownError & { readonly share: number })[] {
  return viewed.errors
    .filter((error) => error.place === place && showing.has(error.status))
    .map((error) => listed(viewed, error))
    .map((shown) => ({ ...shown, share: shareOf(shown.at, end) }));
}

// The percentage of a slider to `end` a moment `at` falls, held to the slider.
export function shareOf(at: number, end: number): number {
  return Math.max(0, Math.min(1, at / Math.max(end, 1))) * 100;
}

// The tick a step of `by` lands on among those `ticked`: the next or previous after the Error `opened`, or, with no
// opened Error ticked, the first after or last before the moment `now`; undefined past either end.
export function hop<Tick extends ShownError>(
  ticked: readonly Tick[],
  opened: ShownError | null,
  now: number,
  by: 1 | -1,
): Tick | undefined {
  const place = ticked.findIndex(({ error }) => error === opened?.error);
  if (place >= 0) {
    return ticked[place + by];
  }
  return by === 1 ? ticked.find(({ at }) => at > now) : ticked.findLast(({ at }) => at < now);
}

// The Whole run panel: its heading, how many figures got better, worse and stayed about the same, as each Condition's
// comparison judged them; and the figures, a group for each Translation direction and row, in the order given, each named
// only in a run of several, and the row none on a benchmark with no rows.
export function wholeRun(viewed: SentToViewer): {
  readonly heading: string;
  readonly groups: readonly {
    readonly direction: string | null;
    readonly row: string | null;
    readonly marks: readonly WholeRunMark[];
  }[];
} {
  const marks = viewed.whole_run;
  const counted = (moved: WholeRunMark["moved"]) => marks.filter((mark) => mark.moved === moved).length;
  const directionOf = (mark: WholeRunMark) => directionNamed(viewed, mark.source, mark.target);
  const several = new Set(marks.map(directionOf)).size > 1;
  const keyOf = (mark: WholeRunMark) => JSON.stringify([directionOf(mark), mark.row]);
  return {
    heading: `${counted("better")} better · ${counted("worse")} worse · ${counted("about the same")} about the same`,
    groups: [...new Map(marks.map((mark) => [keyOf(mark), mark])).entries()].map(([key, first]) => ({
      direction: several ? directionOf(first) : null,
      row: first.row,
      marks: marks.filter((mark) => keyOf(mark) === key),
    })),
  };
}

// Each square's mark, as the grid and its key show it.
export const SQUARE_SIGN: Readonly<Record<FirstSquare["moved"], string>> = {
  worse: "▼",
  better: "▲",
  "about the same": "·",
};

// A square of the first view's grid: its Condition, and its mark with its count of new Errors beside it, if any.
export interface GridSquare {
  readonly square: FirstSquare;
  readonly sign: string;
}

// A card of the first view: its Condition; whether it got worse or better; its new Errors; and a line for each headline
// figure that moved, named with its row.
export interface FirstCardShown {
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly newErrors: number;
  readonly lines: readonly {
    readonly name: string;
    readonly lastRun: string | null;
    readonly thisRun: string;
    readonly moved: WholeRunMark["moved"];
  }[];
}

// What a run shows first, as the Benchmark judged it: its verdict, and whether anything got worse; its grid, a row per
// Condition; a card for each Condition that moved, worse first; those about the same, folded into one line, or null for
// none; and the title of the fold holding every Metric.
export function firstView(viewed: SentToViewer): {
  readonly verdict: string;
  readonly worse: boolean;
  readonly rows: readonly { readonly name: string; readonly square: GridSquare }[];
  readonly cards: readonly FirstCardShown[];
  readonly steady: { readonly title: string; readonly names: readonly string[] } | null;
  readonly everyMetric: string;
} {
  const view = viewed.first_view;
  return {
    verdict: view.verdict,
    worse: view.squares.some(({ moved }) => moved === "worse"),
    rows: view.squares.map((square) => ({
      name: square.name,
      square: { square, sign: SQUARE_SIGN[square.moved] + (square.new_errors > 0 ? String(square.new_errors) : "") },
    })),
    cards: view.cards.map((card) => ({
      name: card.name,
      moved: card.moved,
      newErrors: card.new_errors,
      lines: card.marks.map((mark) => ({
        name: mark.row === null ? mark.name : `${mark.row}: ${mark.name}`,
        lastRun: mark.last_run,
        thisRun: mark.this_run,
        moved: mark.moved,
      })),
    })),
    steady: view.steady.length > 0 ? { title: `About the same in ${view.steady.length}`, names: view.steady } : null,
    everyMetric: "Every Metric, every Condition",
  };
}

// A Clause of the worst-estimated list: its Clip, by picker value; the session's moment it opens at, when its
// translation reached the reader; where and when, said; what was said beside what the reader was shown; and its
// Quality estimate, said.
export interface ShownClause {
  readonly place: string;
  readonly at: number;
  readonly where: string;
  readonly text: string;
  readonly estimate: string;
}

// Each Condition's worst-estimated Clauses, worst first, as this run showed them.
export function worstEstimated(
  viewed: SentToViewer,
): readonly { readonly condition: string; readonly clauses: readonly ShownClause[] }[] {
  return viewed.worst_estimated.map(({ condition, clauses }) => ({
    condition,
    clauses: clauses.map(({ place, at, said, shown, estimate }) => ({
      place,
      at,
      where: `${place} · ${clock(at)}`,
      text: `${said} → ${shownText(shown)}`,
      estimate: String(Math.round(estimate * 100) / 100),
    })),
  }));
}

// Where a square or card of the first view, by its Condition's `name`, goes: its Condition's first Error as listed,
// new first, in that Error's Clip, every Error of the run counting for a run kept with no Condition; or, with no
// Errors, the first Clip it played.
export function squareGoesTo(
  viewed: SentToViewer,
  name: string,
): { readonly place: string; readonly error: ShownError | null } | null {
  const clips = viewed.this_run.clips.filter(({ condition }) => condition === name).map((clip) => clip.name);
  const [error] = viewed.errors
    .filter((each) => clips.length === 0 || clips.includes(each.place))
    .map((each) => listed(viewed, each))
    .sort(
      (one, other) => STATUSES.indexOf(one.error.status) - STATUSES.indexOf(other.error.status) || one.at - other.at,
    );
  if (error !== undefined) {
    return { place: error.error.place, error };
  }
  const square = viewed.first_view.squares.find((each) => each.name === name);
  return square === undefined ? null : { place: square.place, error: null };
}

export function whoIsWho(clip: ViewerClip): {
  readonly speakers: readonly string[];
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
    speakers: [...new Set([...clip.reference, ...clip.who_is_who].map(({ speaker }) => speaker))],
    summary: `${people.length} ${people.length === 1 ? "person" : "people"} · ${notOne === 0 ? "each one voice" : `${notOne} not one voice`}`,
    people,
  };
}

// The iPhone 14 Pro's screen, in points, whose shape the phone keeps at any width.
const PHONE = { width: 393, height: 852 };
// A column's width, in px, at first, and the least and most it can be dragged to; the phone's most is as wide as the
// column's height lets it be. Guessed.
const COLUMNS = {
  errors: { first: 290, least: 180, most: 600 },
  phone: { first: 290, least: 180 },
  currentTime: { first: 360, least: 240, most: 800 },
};

// A width, in px, of each column but the benchmark's own, which takes the rest: the left column, the phone, and on
// Diarization the current-time panel.
export type ColumnWidths<Width> = { readonly errors: Width; readonly phone: Width; readonly currentTime: Width };

// Each column at the columns' `height`, in px, each as dragged, or null until dragged or once reset, with `underPhone`
// px kept under the phone. The phone keeps its shape; with nothing under it, it starts as tall as the column.
export function viewerColumns(
  dragged: ColumnWidths<number | null>,
  height: number,
  underPhone: number,
): ColumnWidths<number> {
  const held = (width: number | null, first: number, least: number, most: number) =>
    Math.max(least, Math.min(most, width ?? first));
  const { errors, phone, currentTime } = COLUMNS;
  const fullHeight = Math.round(((height - underPhone) * PHONE.width) / PHONE.height);
  return {
    errors: held(dragged.errors, errors.first, errors.least, errors.most),
    phone: held(
      dragged.phone,
      underPhone === 0 ? fullHeight : Math.min(phone.first, fullHeight),
      phone.least,
      fullHeight,
    ),
    currentTime: held(dragged.currentTime, currentTime.first, currentTime.least, currentTime.most),
  };
}

// The second of `phone`'s Recording heard at the session's moment `session`, negative before its tap, and back. The
// Reference is on the first Phone's Recording.
export function recordingAt(phone: ViewerPhone, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: ViewerPhone, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

// A Clip as the Viewer shows it: worked out once, then asked at each moment.
export interface ClipShown {
  // The Phone page's screen of the Phone numbered `phone`, Phone 1 first, at the session's moment `session`.
  readonly screenAt: (phone: number, session: number) => Screen;
  // The Phone page's screen of the reader Phone, reading in the run's Target language, at the session's moment
  // `session`.
  readonly readerAt: (session: number) => Screen;
  // The session's end, the same whichever Phone is viewed: the last moment any Phone received a message, such as the
  // Voice names given at the end, or the Trace kept one.
  readonly end: number;
  // The Diarization timeline's rows as the Phone named `phone` is viewed.
  readonly timeline: (phone: string) => DiarizationTimeline;
  // The current-time panel as the Phone named `phone` is viewed, at the Reference's second `at`.
  readonly currentTime: (phone: string, at: number) => CurrentTimeShown;
  // The Reference's second at the session's moment `session`, the timeline's clock, and back.
  readonly toReference: (session: number) => number;
  readonly fromReference: (at: number) => number;
}

export function clipShown(clip: ViewerClip): ClipShown {
  const timelines = new Map<string, DiarizationTimeline>();
  const timeline = (phone: string) => {
    const made = timelines.get(phone) ?? diarizationTimelineOf(clip, phone);
    timelines.set(phone, made);
    return made;
  };
  const shown = clip.phones.map((phone) => screensShown(phone.received, false));
  const nothingSent = screensShown([], false);
  const reader = screensShown(clip.reader, false);
  return {
    screenAt: (phone, session) => (shown[phone] ?? nothingSent)(session),
    readerAt: reader,
    timeline,
    currentTime: (phone, at) => currentTimePanelOf(timeline(phone), insideOf(clip, phone), at),
    toReference: (session) => onReference(clip, session),
    fromReference: (at) => sessionAt(clip.phones[0] as ViewerPhone, at),
    end: Math.max(
      0,
      ...clip.trace.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
  };
}

// One Metric of a Clip: what it means, and its figures in each row, headed by the row's heading in row order.
export interface ScoreShown {
  readonly metric: string;
  readonly meaning: string;
  readonly byRow: readonly { readonly row: string; readonly figures: readonly ShownFigure[] }[];
}

// A Clip's rows' headings; and every Metric with all its figures.
export function scoresShown(clip: ViewerClip): {
  readonly rows: readonly string[];
  readonly every: readonly ScoreShown[];
} {
  const heading = (row: ScoredRow) => row.row.charAt(0).toUpperCase() + row.row.slice(1);
  // Every row holds the same Metrics in the same order.
  const every = (clip.scores[0] as ScoredRow).metrics.map(({ name, meaning }, index) => ({
    metric: name,
    meaning,
    byRow: clip.scores.map((row) => ({ row: heading(row), figures: (row.metrics[index] as ScoredMetric).figures })),
  }));
  return {
    rows: clip.scores.map(heading),
    every,
  };
}

// The session's moment `seconds` as the player's clock shows it, in minutes and seconds, such as 1:05; 0:00 before the
// session starts.
export function clock(seconds: number): string {
  const shown = Math.max(0, seconds);
  return `${Math.floor(shown / 60)}:${String(Math.floor(shown % 60)).padStart(2, "0")}`;
}

// The stretch of the time bar to the session's `end` before `phone`'s tap, at its moment `now`: the percentage
// striped, and what the stripes say, or null for none.
export function sessionBar(
  phone: ViewerPhone,
  now: number,
  end: number,
): { readonly tapShare: number; readonly silence: string | null } {
  const tap = sessionAt(phone, 0);
  const tapShare = shareOf(tap, end);
  const silence =
    tapShare > 0
      ? `No audio before ${clock(tap)}: ${phone.name} hadn't started recording` +
        (now < tap ? ` · starts in ${Math.ceil(tap - now)} s` : "")
      : null;
  return { tapShare, silence };
}

// Time running on in silence, without a Recording: from the session's moment `from`, begun at the page's clock
// `startedAt`, in milliseconds.
export interface Silent {
  readonly from: number;
  readonly startedAt: number;
}

// Play pressed at the session's moment `at`, at the page's clock `ms`: time runs on from there, or from the session's
// start once at its `end`.
export function playFrom(at: number, end: number, ms: number): Silent {
  return { from: at >= end ? 0 : at, startedAt: ms };
}

// The session's moment `silent` has reached at the page's clock `ms`: time runs at the Recording's own speed.
export function silentAt(silent: Silent, ms: number): number {
  return silent.from + (ms - silent.startedAt) / 1000;
}

// The second of `phone`'s Recording that plays the session's moment `session`, once `loaded`; null before its tap or
// while it loads, when the page holds the moment and time runs on in silence.
export function heardAt(phone: ViewerPhone, session: number, loaded: boolean): number | null {
  const second = recordingAt(phone, session);
  return loaded && second >= 0 ? second : null;
}

// A word of the Reference as said, with what became of it, or null when shown right, and that said for a hover;
// and, for a substitution, what was shown instead.
export interface SaidWord {
  readonly text: string;
  readonly fate: WrongWord["kind"] | null;
  readonly told: string;
  readonly instead: string;
}

// A block of a Diarization timeline row, on the Reference's clock: known by `key`, from and to, in the row's `layer`, 0
// at the top, so no block is drawn over another; and the moment a click on it goes to.
export interface Block {
  readonly key: string;
  readonly from: number;
  readonly to: number;
  readonly layer: number;
  readonly goTo: number;
}

// A row of the Diarization timeline: its blocks, and how many layers they take.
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
// like, named short, or "no known voice"; and its turn, which is what selecting it lights.
export interface DriftFlagMark {
  readonly key: string;
  readonly at: number;
  readonly from: number;
  readonly to: number;
  readonly soundsLike: string;
}

// A spot the word scorer made final, on every Phone: each candidate for what was said there, likeliest first, its word
// or null for nothing said here, its chance, and whether it is the one shown.
export interface SpotBlock extends Block {
  readonly candidates: readonly { readonly word: string | null; readonly chance: number; readonly isShown: boolean }[];
}

// The Diarization timeline as one Phone is viewed: Said, each turn of the Reference with its words' fates; On the phone,
// each line from when it appeared; Heard, each Live line the Phone heard; Words, each spot made final on any Phone; and
// Who said it, each turn given to a voice, and each drift flag, only watched.
export interface DiarizationTimeline {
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

function diarizationTimelineOf(clip: ViewerClip, phone: string): DiarizationTimeline {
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
              from: onReference(clip, moment.drift.start),
              to: onReference(clip, moment.drift.end),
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

function currentTimePanelOf(
  timeline: DiarizationTimeline,
  inside: ReturnType<typeof insideOf>,
  at: number,
): CurrentTimeShown {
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

// The Diarization timeline's row labels' width, in px; and its zooms, in px a second, the first about 20 s across a timeline
// beside the other columns on a 1800 px window. Guessed.
export const TIMELINE_LABELS = 112;
export const ZOOMS = [12, 20, 34, 55, 90, 150, 240] as const;
export const FIRST_ZOOM = 2;

// The Diarization timeline `width` px wide, labels and all, at `pxPerSecond`, showing the Reference's second `view` under
// its red line, which stays in the middle: where each second is drawn, the seconds across, its ruler's marks, and
// whether a span is in sight right of the labels.
export function timelineFrame(
  view: number,
  width: number,
  pxPerSecond: number,
): {
  readonly x: (at: number) => number;
  readonly across: number;
  readonly marks: readonly number[];
  readonly seen: (span: { readonly from: number; readonly to: number }) => boolean;
} {
  const middle = TIMELINE_LABELS + (width - TIMELINE_LABELS) / 2;
  const x = (at: number) => middle + (at - view) * pxPerSecond;
  const across = (width - TIMELINE_LABELS) / pxPerSecond;
  // A mark every few seconds, closer the nearer the zoom, so marks stay apart. Guessed.
  const step = pxPerSecond >= 90 ? 1 : pxPerSecond >= 34 ? 2 : pxPerSecond >= 20 ? 5 : 10;
  const marks: number[] = [];
  for (let mark = Math.max(0, Math.floor((view - across / 2) / step) * step); mark < view + across / 2 + step; ) {
    marks.push(mark);
    mark += step;
  }
  // A little past either edge, so a block sliding in is already drawn.
  const seen = ({ from, to }: { readonly from: number; readonly to: number }) =>
    x(to) > TIMELINE_LABELS - 20 && x(from) < width + 20;
  return { x, across, marks, seen };
}

// The Reference's second a drag of the timeline `moved` px right, begun at `from`, scrubs to: earlier, never before 0.
export function scrubbed(from: number, moved: number, pxPerSecond: number): number {
  return Math.max(0, from - moved / pxPerSecond);
}

// A glide of the timeline from the second `from` to `to`, begun at the page's clock `startedAt`, in milliseconds.
export interface Glide {
  readonly from: number;
  readonly to: number;
  readonly startedAt: number;
}

// How long a glide takes, in milliseconds: long enough for the eye to follow, short enough not to wait for. Guessed.
const GLIDE_MS = 200;

// The second `glide` shows at the page's clock `ms`, and whether it is done.
export function glideAt(glide: Glide, ms: number): { readonly at: number; readonly done: boolean } {
  const share = Math.min(1, Math.max(0, (ms - glide.startedAt) / GLIDE_MS));
  return { at: glide.from + (glide.to - glide.from) * (1 - (1 - share) ** 3), done: share >= 1 };
}
