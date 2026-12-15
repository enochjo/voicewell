// Watching's data half: what Watching shows of a run, and of a saved Test clip at a moment, with no drawing in it, so it
// can be tested without a browser.

import { next, opened, type Screen, type Step } from "../../../../../phone_page/src/pure_piece";
import {
  type FirstSquare,
  type Flag,
  type Moment as KeptMoment,
  type Lane,
  type Received,
  type ScoredMeasure,
  type ScoredRow,
  type ShownFigure,
  SLOW_TO_APPEAR_PAST_S,
  type Turn,
  type Watched,
  type WatchedClip,
  type WatchedPhone,
  type WatchedStretch,
  type WatchedTranslationRun,
  type WholeRunMark,
  type WrongWord,
} from "./watching_file";

// A Test clip of the run, as the clip picker offers it.
export interface Choice {
  readonly value: string;
  readonly text: string;
  readonly watched: WatchedClip;
}

// The clip picker: every Test clip the run played, as the after side played it, a group for each situation; nothing
// until the run arrives.
export function menu(
  watched: Watched | null,
): readonly { readonly label: string; readonly choices: readonly Choice[] }[] {
  const clips = watched?.route === "hearing" ? watched.after.clips : [];
  return [...new Set(clips.map((clip) => clip.situation))].map((situation) => ({
    label: situation,
    choices: clips
      .filter((clip) => clip.situation === situation)
      .map((clip) => ({ value: clip.name, text: clip.name, watched: clip })),
  }));
}

// The title bar's line under the title: which run, and, for a before side kept from an earlier run, which.
export function heading(watched: Watched): string {
  const kept = watched.kept_from === null ? "" : ` · before kept from run ${watched.kept_from}`;
  return `Run ${watched.run}, before and after${kept}`;
}

// A language of the run, by its name in English, as every label on the page names it.
function languageNamed(watched: Watched, code: string): string {
  return watched.languages.find((language) => language.code === code)?.name ?? code;
}

// A reading of the run, said plainly, as the Bench names it: "English read in Korean", or the language heard alone.
function readingNamed(watched: Watched, spoken: string, reading: string | null): string {
  return reading === null
    ? languageNamed(watched, spoken)
    : `${languageNamed(watched, spoken)} read in ${languageNamed(watched, reading)}`;
}

// The title row's languages: with one spoken language, the run's languages said plainly, such as "Korean → English,
// Spanish", or the language heard; with several, a chip naming each spoken one.
export function runLanguages(watched: Watched): { readonly text: string | null; readonly chips: readonly string[] } {
  const [spoken] = watched.spoken;
  if (watched.spoken.length !== 1 || spoken === undefined) {
    return { text: null, chips: watched.spoken.map((code) => languageNamed(watched, code)) };
  }
  const read = watched.languages.filter(({ code }) => code !== spoken).map(({ name }) => name);
  return {
    text: [languageNamed(watched, spoken), ...(read.length > 0 ? [read.join(", ")] : [])].join(" → "),
    chips: [],
  };
}

// The language grid's columns: one per language of the run, in its order, each by its code and heading. A run of one
// spoken language heads them by what each did, "<Spoken> said" and "<Reading> on the phone"; a run of several, whose
// columns are said in some rows and read in others, by each language's name alone.
export function languageGrid(
  run: WatchedTranslationRun,
): readonly { readonly code: string; readonly heading: string }[] {
  const one = run.spoken.length === 1;
  return run.languages.map(({ code, name }) => ({
    code,
    heading: !one ? name : run.spoken.includes(code) ? `${name} said` : `${name} on the phone`,
  }));
}

// Whether a Flag is on the after side alone, on both, or on the before side alone, in the order listed.
export type Status = Flag["status"];
const STATUSES: readonly Status[] = ["new", "still there", "fixed"];

// A Flag as listed: the group it is listed in, its Language pair on Translation or its kind on Hearing; when, at the
// moment of the clip or stretch it is in; where and when, said; and what was said beside what the phone showed, the
// after side's or, for a Flag fixed, the before side's.
export interface ShownFlag {
  readonly flag: Flag;
  readonly group: string;
  readonly at: number;
  readonly where: string;
  readonly text: string;
}

// `flag` as listed: on Hearing, its moment timed on its Test clip's first Phone's Recording, as either side played it;
// on Translation, when its Clause first showed in its stretch, and where by its Test meeting's clock.
function listed(watched: Watched, flag: Flag): ShownFlag {
  const text = `${flag.said} → ${shownText((flag.status === "fixed" ? flag.before : flag.after) ?? "")}`;
  if (watched.route === "translation") {
    const group = readingNamed(watched, flag.spoken, flag.reading);
    const stretch = [...watched.after.stretches, ...watched.before.stretches].find(
      ({ place }) => place === flag.place,
    ) as WatchedStretch;
    return { flag, group, at: flag.to_s, where: `${stretch.meeting} · ${clock(stretch.from_s + flag.to_s)}`, text };
  }
  const clip = [...watched.after.clips, ...watched.before.clips].find(({ name }) => name === flag.place);
  const at = sessionAt((clip as WatchedClip).phones[0] as WatchedPhone, flag.from_s);
  return { flag, group: flag.kind, at, where: `${flag.place} · ${clock(at)}`, text };
}

// What a side showed in a Flag's place, said plainly.
function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

// The Flags column, the run's Flags with a status `showing`: the title bar's counts of every Flag by status; and one
// group per Language pair on Translation, each Flag saying its kind, or per kind on Hearing, the worst first, most new
// then most in all, it alone open at first; new first within each, then by time.
export function flagsShown(
  watched: Watched,
  showing: ReadonlySet<Status>,
): {
  readonly counts: Readonly<Record<Status, number>>;
  readonly groups: readonly {
    readonly title: string;
    readonly newCount: number;
    readonly open: boolean;
    readonly flags: readonly ShownFlag[];
  }[];
} {
  const counts = { new: 0, "still there": 0, fixed: 0 };
  for (const flag of watched.flags) {
    counts[flag.status] += 1;
  }
  const shown = watched.flags.filter((flag) => showing.has(flag.status)).map((flag) => listed(watched, flag));
  const groups = [...new Set(shown.map(({ group }) => group))]
    .map((title) => {
      const flags = shown
        .filter(({ group }) => group === title)
        .sort(
          (one, other) => STATUSES.indexOf(one.flag.status) - STATUSES.indexOf(other.flag.status) || one.at - other.at,
        );
      return { title, newCount: flags.filter(({ flag }) => flag.status === "new").length, flags };
    })
    .sort((one, other) => other.newCount - one.newCount || other.flags.length - one.flags.length);
  return { counts, groups: groups.map((group, place) => ({ ...group, open: place === 0 })) };
}

// What each side showed in a Flag's place, before then after: on Hearing the line shown, on Translation the reading,
// named by its Reading language.
export function beforeAndAfter(flag: Flag, watched: Watched): readonly (readonly [string, string])[] {
  if (flag.reading !== null) {
    const reading = languageNamed(watched, flag.reading);
    const read = (side: string | null) => side ?? "no Clause said like it";
    return [
      [`${reading} before`, read(flag.before)],
      [`${reading} after`, read(flag.after)],
    ];
  }
  const shown = (side: string | null) => (side === null ? "no such turn played" : shownText(side));
  return [
    ["Before the change", shown(flag.before)],
    ["After the change", shown(flag.after)],
  ];
}

// The slider's ticks over the session to its `end`: each Flag with a status `showing` in the Test clip named `place`, at
// the percentage of the slider its moment falls, in the order they happened.
export function ticks(
  watched: Watched,
  place: string,
  showing: ReadonlySet<Status>,
  end: number,
): readonly (ShownFlag & { readonly share: number })[] {
  return watched.flags
    .filter((flag) => flag.place === place && showing.has(flag.status))
    .map((flag) => listed(watched, flag))
    .map((shown) => ({ ...shown, share: shareOf(shown.at, end) }));
}

// The percentage of a slider to `end` a moment `at` falls, held to the slider.
export function shareOf(at: number, end: number): number {
  return Math.max(0, Math.min(1, at / Math.max(end, 1))) * 100;
}

// The tick a step of `by` lands on among those `ticked`: the next or previous after the Flag `opened`, or, with no
// opened Flag ticked, the first after or last before the moment `now`; undefined past either end.
export function hop<Tick extends ShownFlag>(
  ticked: readonly Tick[],
  opened: ShownFlag | null,
  now: number,
  by: 1 | -1,
): Tick | undefined {
  const place = ticked.findIndex(({ flag }) => flag === opened?.flag);
  if (place >= 0) {
    return ticked[place + by];
  }
  return by === 1 ? ticked.find(({ at }) => at > now) : ticked.findLast(({ at }) => at < now);
}

// The Whole run panel: its heading, how many figures got better, worse and stayed about the same, as each reading's
// comparison judged them; and the figures, a group for each reading and row, in the order given, each reading named
// only in a run of several, and the row none on a route with no rows.
export function wholeRun(watched: Watched): {
  readonly heading: string;
  readonly groups: readonly {
    readonly pair: string | null;
    readonly row: string | null;
    readonly marks: readonly WholeRunMark[];
  }[];
} {
  const marks = watched.whole_run;
  const counted = (moved: WholeRunMark["moved"]) => marks.filter((mark) => mark.moved === moved).length;
  const readingOf = (mark: WholeRunMark) => readingNamed(watched, mark.spoken, mark.reading);
  const several = new Set(marks.map(readingOf)).size > 1;
  const keyOf = (mark: WholeRunMark) => JSON.stringify([readingOf(mark), mark.row]);
  return {
    heading: `${counted("better")} better · ${counted("worse")} worse · ${counted("about the same")} about the same`,
    groups: [...new Map(marks.map((mark) => [keyOf(mark), mark])).entries()].map(([key, first]) => ({
      pair: several ? readingOf(first) : null,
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
  "no limit yet": "?",
  "not played": "–",
};

// A square of the first view's grid: its reading, and its mark with its count of new Flags beside it, if any.
export interface GridSquare {
  readonly square: FirstSquare;
  readonly sign: string;
}

// A card of the first view: its reading; whether it got worse or better; its new Flags; and a line for each headline
// figure that moved, named with its row on Hearing.
export interface FirstCardShown {
  readonly spoken: string;
  readonly reading: string | null;
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly newFlags: number;
  readonly lines: readonly {
    readonly name: string;
    readonly before: string;
    readonly after: string;
    readonly moved: WholeRunMark["moved"];
  }[];
}

// What a run shows first, as the Bench judged it: its verdict, and whether anything got worse; its grid, on Translation
// a row for each language said in and a column for each read in, a square where a pair was named, on Hearing a row per
// table with no columns; a card for each reading that moved, worse first; the readings about the same, folded into one
// line, or null for none; its notes; and the title of the fold holding every Measure.
export function firstView(watched: Watched): {
  readonly verdict: string;
  readonly worse: boolean;
  readonly grid: {
    readonly columns: readonly string[];
    readonly rows: readonly { readonly name: string; readonly squares: readonly (GridSquare | null)[] }[];
  };
  readonly cards: readonly FirstCardShown[];
  readonly steady: { readonly title: string; readonly names: readonly string[] } | null;
  readonly notes: readonly string[];
  readonly everyMeasure: string;
} {
  const view = watched.first_view;
  const shown = (square: FirstSquare): GridSquare => ({
    square,
    sign: SQUARE_SIGN[square.moved] + (square.new_flags > 0 ? String(square.new_flags) : ""),
  });
  const translation = view.read_in.length > 0;
  const rows = translation
    ? view.said_in.map((spoken) => ({
        name: languageNamed(watched, spoken),
        squares: view.read_in.map((reading) => {
          const square = view.squares.find((each) => each.spoken === spoken && each.reading === reading);
          return square === undefined ? null : shown(square);
        }),
      }))
    : view.squares.map((square) => ({ name: square.name, squares: [shown(square)] }));
  return {
    verdict: view.verdict,
    worse: view.squares.some(({ moved }) => moved === "worse"),
    grid: { columns: view.read_in.map((code) => languageNamed(watched, code)), rows },
    cards: view.cards.map((card) => ({
      spoken: card.spoken,
      reading: card.reading,
      name: card.name,
      moved: card.moved,
      newFlags: card.new_flags,
      lines: card.marks.map((mark) => ({
        name: mark.row === null ? mark.name : `${mark.row}: ${mark.name}`,
        before: mark.before,
        after: mark.after,
        moved: mark.moved,
      })),
    })),
    steady: view.steady.length > 0 ? { title: `About the same in ${view.steady.length}`, names: view.steady } : null,
    notes: view.notes,
    everyMeasure: `Every Measure, every ${translation ? "Language pair" : "table"}`,
  };
}

// Where a square or card of the first view goes: its reading's first Flag as listed, new first, in that Flag's place;
// or, for a reading with no Flags, the first Test clip or stretch it played; null for a reading not played.
export function pairGoesTo(
  watched: Watched,
  spoken: string,
  reading: string | null,
): { readonly place: string; readonly flag: ShownFlag | null } | null {
  const [flag] = watched.flags
    .filter((each) => each.spoken === spoken && each.reading === reading)
    .map((each) => listed(watched, each))
    .sort((one, other) => STATUSES.indexOf(one.flag.status) - STATUSES.indexOf(other.flag.status) || one.at - other.at);
  if (flag !== undefined) {
    return { place: flag.flag.place, flag };
  }
  const square = watched.first_view.squares.find((each) => each.spoken === spoken && each.reading === reading);
  return square?.place == null ? null : { place: square.place, flag: null };
}

export function whoIsWho(clip: WatchedClip): {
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
    speakers: [...new Set([...clip.answer_key, ...clip.who_is_who].map(({ speaker }) => speaker))],
    summary: `${people.length} ${people.length === 1 ? "person" : "people"} · ${notOne === 0 ? "each one voice" : `${notOne} not one voice`}`,
    people,
  };
}

// The iPhone 14 Pro's screen, in points, whose shape the phone keeps at any width.
const PHONE = { width: 393, height: 852 };
// A column's width, in px, at first, and the least and most it can be dragged to; the phone's most is as wide as the
// column's height lets it be. Guessed.
const COLUMNS = {
  flags: { first: 290, least: 180, most: 600 },
  phone: { first: 290, least: 180 },
  at: { first: 360, least: 240, most: 800 },
};

// A width, in px, of each column but the route's own, which takes the rest: the left column, the phone, and on
// Hearing the At panel.
export type ColumnWidths<Width> = { readonly flags: Width; readonly phone: Width; readonly at: Width };

// Each column at the columns' `height`, in px, each as dragged, or null until dragged or once reset, with `underPhone`
// px kept under the phone. The phone keeps its shape; with nothing under it, it starts as tall as the column.
export function watchingColumns(
  dragged: ColumnWidths<number | null>,
  height: number,
  underPhone: number,
): ColumnWidths<number> {
  const held = (width: number | null, first: number, least: number, most: number) =>
    Math.max(least, Math.min(most, width ?? first));
  const { flags, phone, at } = COLUMNS;
  const fullHeight = Math.round(((height - underPhone) * PHONE.width) / PHONE.height);
  return {
    flags: held(dragged.flags, flags.first, flags.least, flags.most),
    phone: held(
      dragged.phone,
      underPhone === 0 ? fullHeight : Math.min(phone.first, fullHeight),
      phone.least,
      fullHeight,
    ),
    at: held(dragged.at, at.first, at.least, at.most),
  };
}

// The second of `phone`'s Recording heard at the session's moment `session`, negative before its tap, and back. The
// Answer key is on the first Phone's Recording.
export function recordingAt(phone: WatchedPhone, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: WatchedPhone, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

// A Phone page opened from an Invite link, so the first message it received, its state, lets it into the session.
const JOINING = "http://watching/?session_address=http%3A%2F%2Fsession&invite=watching";

// Every screen the Phone page showed, from when, in order, each message and each highlight's end at its own moment, so
// dragging to any moment shows the screen exactly as it was then, no message fed twice or skipped.
function screens(received: readonly Received[]): { readonly at: number; readonly screen: Screen }[] {
  let screen = opened(JOINING).screen;
  const shown = [{ at: Number.NEGATIVE_INFINITY, screen }];
  const highlightsEnding: { at: number; correction: number }[] = [];
  const take = (at: number, step: Step) => {
    screen = step.screen;
    for (const effect of step.effects) {
      if (effect.kind === "highlight_for") {
        highlightsEnding.push({ at: at + effect.seconds, correction: effect.correction });
      }
    }
    shown.push({ at, screen });
  };
  const endHighlightsUntil = (until: number) => {
    highlightsEnding.sort((one, other) => one.at - other.at);
    for (let ending = highlightsEnding[0]; ending !== undefined && ending.at <= until; ending = highlightsEnding[0]) {
      highlightsEnding.shift();
      take(ending.at, next(screen, { kind: "highlight_over", correction: ending.correction }));
    }
  };
  for (const { at, message } of received) {
    endHighlightsUntil(at);
    take(at, next(screen, { kind: "message_arrived", text: JSON.stringify(message) }));
  }
  endHighlightsUntil(Number.POSITIVE_INFINITY);
  return shown;
}

// The screen shown at `at`: the last that began by then.
function screenAt(shown: readonly { readonly at: number; readonly screen: Screen }[], at: number): Screen {
  let low = 0;
  let high = shown.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if ((shown[middle]?.at ?? 0) <= at) {
      low = middle;
    } else {
      high = middle - 1;
    }
  }
  return (shown[low] as { readonly screen: Screen }).screen;
}

// A Test clip as Watching shows it: worked out once, then asked at each moment.
export interface ClipShown {
  // The Phone page's screen of the Phone numbered `phone`, Phone 1 first, at the session's moment `session`.
  readonly screenAt: (phone: number, session: number) => Screen;
  // The session's end, the same whichever Phone is watched: the last moment any Phone received a message, such as the
  // Voice names given at the end, or the Intestines kept one.
  readonly end: number;
  // The Hearing timeline's rows as the Phone named `phone` is watched.
  readonly timeline: (phone: string) => HearingTimeline;
  // The At panel as the Phone named `phone` is watched, at the Answer key's second `at`.
  readonly at: (phone: string, at: number) => AtShown;
  // The Answer key's second at the session's moment `session`, the timeline's clock, and back.
  readonly toAnswerKey: (session: number) => number;
  readonly fromAnswerKey: (at: number) => number;
}

export function clipShown(clip: WatchedClip): ClipShown {
  const timelines = new Map<string, HearingTimeline>();
  const timeline = (phone: string) => {
    const made = timelines.get(phone) ?? hearingTimelineOf(clip, phone);
    timelines.set(phone, made);
    return made;
  };
  const shown = clip.phones.map((phone) => screens(phone.received));
  return {
    screenAt: (phone, session) => screenAt(shown[phone] ?? [], session),
    timeline,
    at: (phone, at) => atPanelOf(timeline(phone), insideOf(clip, phone), at),
    toAnswerKey: (session) => onAnswerKey(clip, session),
    fromAnswerKey: (at) => sessionAt(clip.phones[0] as WatchedPhone, at),
    end: Math.max(
      0,
      ...clip.intestines.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
  };
}

// One Measure of a Test clip: what it means, its limit as said or null for none, and its figures in each row, headed by
// the row's heading in row order, each marked if past that limit.
export interface ScoreShown {
  readonly measure: string;
  readonly meaning: string;
  readonly limit: string | null;
  readonly byRow: readonly { readonly row: string; readonly figures: readonly ShownFigure[] }[];
}

// A Test clip's rows' headings, the picked Moments' first; and every Measure with all its figures.
export function scoresShown(clip: WatchedClip): {
  readonly rows: readonly string[];
  readonly every: readonly ScoreShown[];
} {
  const heading = (row: ScoredRow) => row.row.charAt(0).toUpperCase() + row.row.slice(1);
  // Every row holds the same Measures in the same order.
  const every = (clip.scores[0] as ScoredRow).measures.map(({ name, meaning, limit }, index) => ({
    measure: name,
    meaning,
    limit,
    byRow: clip.scores.map((row) => ({ row: heading(row), figures: (row.measures[index] as ScoredMeasure).figures })),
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
  phone: WatchedPhone,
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
export function heardAt(phone: WatchedPhone, session: number, loaded: boolean): number | null {
  const second = recordingAt(phone, session);
  return loaded && second >= 0 ? second : null;
}

// A stretch of a Translation run, as the picker offers it.
export interface StretchChoice {
  readonly value: string;
  readonly text: string;
  readonly watched: WatchedStretch;
}

// The Translation run's picker: every stretch it played, as the after side played it, a group for each Test meeting,
// each by when in its meeting it ran; nothing until the run arrives.
export function stretchMenu(
  watched: Watched | null,
): readonly { readonly label: string; readonly choices: readonly StretchChoice[] }[] {
  const stretches = watched?.route === "translation" ? watched.after.stretches : [];
  return [...new Set(stretches.map((each) => each.meeting))].map((meeting) => ({
    label: meeting,
    choices: stretches
      .filter((each) => each.meeting === meeting)
      .map((each) => ({
        value: each.place,
        text: `${clock(each.from_s)} to ${clock(each.to_s)}`,
        watched: each,
      })),
  }));
}

// A Clause's wait, in seconds, up to which it is quick, guessed as Lag typically runs about 3 s; and past which it is
// slow, as it is flagged.
const QUICK = 3;
const SLOW = SLOW_TO_APPEAR_PAST_S;
// The "Took to appear" bar's scale, in seconds across its full width: a longer wait runs off its end and fades. Guessed,
// as twice the slow wait.
const TOOK_TO_APPEAR_SCALE = 10;
// The dashed guides across every "Took to appear" bar, at the quick and slow waits, each at its percentage of the bar.
export const TOOK_TO_APPEAR_GUIDES = [QUICK, SLOW].map((seconds) => ({
  seconds,
  at: (seconds / TOOK_TO_APPEAR_SCALE) * 100,
}));

// A wait or a Meaning score judged at a glance, green to its first guide, amber to its second, red past.
export type Judged = "green" | "amber" | "red";
const judged = (value: number, green: number, amber: number): Judged =>
  value <= green ? "green" : value <= amber ? "amber" : "red";
// The Meaning score of a Clause that kept its meaning, guessed: lower is better, about 0 to 25. The most of one a
// little off is its Language pair's limit, past which it is flagged as strayed.
const MEANING_KEPT = 2;
const DRIFT_SAID: Readonly<Record<Judged, string>> = { green: "kept", amber: "a little off", red: "strayed" };

// What one reader saw of a Clause, in its Reading language's column at a moment: the language and its text; whether
// it is waiting, said but not yet on that reader's phone; its "Took to appear" bar, as a percentage of the scale; its
// wait said; and its Meaning score, judged in words by its Language pair's limit and given.
export interface ReadingCell {
  readonly language: string;
  readonly text: string;
  readonly waiting: boolean;
  readonly bar: { readonly width: number; readonly colour: Judged; readonly fades: boolean };
  readonly wait: { readonly text: string; readonly slow: boolean };
  readonly drift: { readonly words: string; readonly colour: Judged; readonly score: string };
}

// One Clause's row of the language grid at a moment: the column it was said in, its words as said, and when, said;
// whether it was said by then; and a cell per column, null where it was said or where no reader read it.
export interface ClauseRow {
  readonly column: number;
  readonly words: string;
  readonly at: string;
  readonly said: boolean;
  readonly cells: readonly (ReadingCell | null)[];
}

// A Translation stretch as Watching shows it: worked out once, then asked at each moment, in seconds of the stretch.
export interface StretchShown {
  // Each of its readers' phones, said, in the order played: "<Reading> reader's phone" in a run of one spoken language,
  // else "<Spoken> read in <Reading>".
  readonly readers: readonly string[];
  // The screen of the reader at `reader` in `readers`, the first unless given, at `at`.
  readonly screenAt: (at: number, reader?: number) => Screen;
  // Each Clause's row at `at`, in the order said, and the row the now line is drawn under, -1 above them all.
  readonly rowsAt: (at: number) => { readonly rows: readonly ClauseRow[]; readonly nowAfter: number };
  // The stretch's end, or the last moment any reader was sent a message, whichever is later.
  readonly end: number;
  // When each Clause was said, in the order said, in seconds of the stretch.
  readonly saidAt: readonly number[];
}

// The Phone's state a reader's Phone was let in with, so it shows the Bubbles it was sent.
const LET_IN: Received = { at: Number.NEGATIVE_INFINITY, message: { kind: "guests_phone", audio_path: "/audio" } };

// A stretch of `run`, each reading judged by its Language pair's Meaning-strayed limit, none strayed while it has none.
export function stretchShown(stretch: WatchedStretch, run: WatchedTranslationRun): StretchShown {
  const columns = run.languages.map(({ code }) => code);
  const limitOf = (spoken: string, reading: string) =>
    run.pairs.find((pair) => pair.spoken === spoken && pair.reading === reading)?.meaning_strayed_past ??
    Number.POSITIVE_INFINITY;
  const shown = stretch.readers.map(({ received }) => screens([LET_IN, ...received]));
  const one = run.spoken.length === 1;
  const rowsAt = (at: number) => {
    const rows = stretch.clauses.map((clause): ClauseRow => {
      const said = clause.said_s <= at;
      return {
        column: columns.indexOf(clause.spoken),
        words: clause.said,
        at: `${clause.said_s.toFixed(1)} s`,
        said,
        cells: columns.map((code) => {
          const reading = clause.readings.find(({ language }) => language === code);
          if (code === clause.spoken || reading === undefined) {
            return null;
          }
          const lag = reading.lag_s;
          const drift = judged(reading.meaning_score, MEANING_KEPT, limitOf(clause.spoken, code));
          return {
            language: code,
            text: reading.text,
            waiting: said && at < reading.shown_s,
            bar: {
              width: (Math.min(lag, TOOK_TO_APPEAR_SCALE) / TOOK_TO_APPEAR_SCALE) * 100,
              colour: judged(lag, QUICK, SLOW),
              fades: lag > TOOK_TO_APPEAR_SCALE,
            },
            wait: { text: `${lag.toFixed(1)} s`, slow: lag > SLOW },
            drift: { words: DRIFT_SAID[drift], colour: drift, score: reading.meaning_score.toFixed(1) },
          };
        }),
      };
    });
    return { rows, nowAfter: rows.findLastIndex((row) => row.said) };
  };
  return {
    readers: stretch.readers.map(({ spoken, reading }) =>
      one ? `${languageNamed(run, reading)} reader's phone` : readingNamed(run, spoken, reading),
    ),
    screenAt: (at, reader = 0) => {
      const chosen = shown[reader] ?? shown[0];
      return chosen === undefined ? screenAt(screens([LET_IN]), at) : screenAt(chosen, at);
    },
    rowsAt,
    end: Math.max(
      stretch.to_s - stretch.from_s,
      ...stretch.readers.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
    saidAt: stretch.clauses.map(({ said_s }) => said_s),
  };
}

// Where the Clause panel's now line falls among its rows, each `rowHeight` px tall, Clauses said at `saidAt` in a
// stretch to its `end`: `y` is how far down the rows, in px, the stretch's moment `at` falls, under the last row said
// by then and gliding toward the next as its moment nears; `at` is the moment `y` px down falls at, so a drag or a
// scroll of the rows can move time. Past the last row the line runs on a row's height to the stretch's end.
export function clauseTrack(
  saidAt: readonly number[],
  end: number,
  rowHeight: number,
): { readonly y: (at: number) => number; readonly at: (y: number) => number } {
  // Each row's moment, never before the one above it, so the line only ever moves down as time runs on.
  const moments: number[] = [];
  for (const said of saidAt) {
    moments.push(Math.max(said, moments.at(-1) ?? 0));
  }
  const last = moments.at(-1) ?? 0;
  const knots = [
    { at: 0, y: 0 },
    ...moments.map((at, row) => ({ at, y: (row + 1) * rowHeight })),
    { at: Math.max(end, last), y: (moments.length + 1) * rowHeight },
  ];
  const y = (at: number) => {
    // The last knot reached; a row said at 0 is under the line from the start.
    const reached = knots.findLastIndex((knot) => knot.at <= at);
    const from = knots[Math.max(0, reached)] as (typeof knots)[number];
    const to = knots[reached + 1];
    if (reached < 0 || to === undefined) {
      return from.y;
    }
    return from.y + ((at - from.at) / (to.at - from.at)) * (to.y - from.y);
  };
  const at = (down: number) => {
    const held = Math.max(0, Math.min((knots.at(-1) as (typeof knots)[number]).y, down));
    const reached = Math.max(
      0,
      knots.findLastIndex((knot) => knot.y <= held),
    );
    const from = knots[reached] as (typeof knots)[number];
    const to = knots[reached + 1];
    return to === undefined ? from.at : from.at + ((held - from.y) / (to.y - from.y)) * (to.at - from.at);
  };
  return { y, at };
}

// A word of the Answer key as said, with what became of it, or null when shown right, and that said for a hover;
// and, when misheard, what was shown instead.
export interface SaidWord {
  readonly text: string;
  readonly fate: WrongWord["kind"] | null;
  readonly told: string;
  readonly instead: string;
}

// A block of a Hearing timeline row, on the Answer key's clock: known by `key`, from and to, in the row's `layer`, 0
// at the top, so no block is drawn over another; and the moment a click on it goes to.
export interface Block {
  readonly key: string;
  readonly from: number;
  readonly to: number;
  readonly layer: number;
  readonly goTo: number;
}

// A row of the Hearing timeline: its blocks, and how many layers they take.
export interface Row<Kind extends Block> {
  readonly blocks: readonly Kind[];
  readonly layers: number;
}

// A line on the phone, under its Temporary voice as the phone names it, such as V2, and that voice's speaker, if any.
export interface ShownBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  readonly words: string;
  // Its wait to appear said, such as "1.4 s late", only when slow; and said in full, and whether slow or never shown.
  readonly late: string | null;
  readonly wait: { readonly text: string; readonly slow: boolean };
  // Whether its voice is one speaker's while another said its words, and that said.
  readonly givenToOther: boolean;
  readonly mismatch: string | null;
}

// A turn credited to a Temporary voice, as the voice is named, or "new voice", and that voice's speaker, if any.
export interface CreditBlock extends Block {
  readonly voice: string;
  readonly speaker: string | undefined;
  // Whether its voice is no one's yet, and whether it is one speaker's while another said the turn.
  readonly unsettled: boolean;
  readonly givenToOther: boolean;
}

// The Hearing timeline as one Phone is watched: Said, each turn of the Answer key with its words' fates; On the phone,
// each line from when it appeared; Heard, each Live line the Phone heard; and Who said it, each turn's credit.
export interface HearingTimeline {
  readonly said: Row<Block & { readonly speaker: string; readonly words: readonly SaidWord[] }>;
  readonly shown: Row<ShownBlock>;
  readonly heard: Row<Block & { readonly words: string }>;
  readonly credits: Row<CreditBlock>;
}

// A voice as the timeline names it, short: V2 for Voice 2, T3 for Temporary voice 3.
const named = (voice: string) => voice.replace(/^Temporary voice /, "T").replace(/^[Vv]oice /, "V");

// The real speaker whose words most of a voice's shown right were, if any.
function speakerOf(clip: WatchedClip, voice: string): string | undefined {
  return clip.who_is_who.find(({ voices }) => voices.some((each) => each.toLowerCase() === voice.toLowerCase()))
    ?.speaker;
}

// The real speaker who said what was given to `speaker`'s voice from `from` to `to`, when someone else did, else null.
function givenTo(clip: WatchedClip, speaker: string | undefined, from: number, to: number): string | null {
  const talker = speakerOver(clip, from, to);
  return speaker !== undefined && talker !== undefined && talker !== speaker ? talker : null;
}

// The real speaker talking most from `from` to `to`, the first of any as much, if anyone.
function speakerOver(clip: WatchedClip, from: number, to: number): string | undefined {
  let most = 0;
  let speaker: string | undefined;
  for (const turn of clip.answer_key) {
    const overlap = Math.min(turn.end_s, to) - Math.max(turn.start_s, from);
    if (overlap > most) {
      most = overlap;
      speaker = turn.speaker;
    }
  }
  return speaker;
}

// Each Answer key turn's words, as `turn` numbers them, with what became of each.
function saidWords(clip: WatchedClip, turn: number): readonly SaidWord[] {
  return (clip.answer_key[turn] as Turn).words.map((word) => {
    const wrong = clip.wrong_words.find((each) => each.turn === turn && each.start_s === word.start_s);
    const told =
      wrong === undefined
        ? ""
        : wrong.kind === "missed"
          ? "missed"
          : wrong.kind === "misheard"
            ? `shown as "${wrong.shown}"`
            : `shown as ${wrong.voice}'s`;
    return { text: word.text, fate: wrong?.kind ?? null, told, instead: wrong?.kind === "misheard" ? wrong.shown : "" };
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

// The watched Phone's own, or the whole session's.
const isWatched = (each: { readonly phone: string | null }, phone: string) =>
  each.phone === null || each.phone === phone;

// The Answer key's second at the session's moment `session`: the Answer key is timed on the first Phone's Recording.
function onAnswerKey(clip: WatchedClip, session: number): number {
  return recordingAt(clip.phones[0] as WatchedPhone, session);
}

// What the Intestines kept of the Phone named `phone` or the whole session, each at its second of the Answer key.
function insideOf(clip: WatchedClip, phone: string): readonly { readonly moment: KeptMoment; readonly at: number }[] {
  return clip.intestines
    .filter((moment) => isWatched(moment, phone))
    .map((moment) => ({ moment, at: onAnswerKey(clip, moment.at) }));
}

function hearingTimelineOf(clip: WatchedClip, phone: string): HearingTimeline {
  const inside = insideOf(clip, phone);
  const lines = new Map<number, (typeof inside)[number][]>();
  for (const each of inside) {
    if (each.moment.live_line != null) {
      lines.set(each.moment.live_line, [...(lines.get(each.moment.live_line) ?? []), each]);
    }
  }
  return {
    said: layered(
      clip.answer_key.map((turn, index) => ({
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
        const wait = line.first_shown_s ?? 0;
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
          late: line.slow ? `${wait.toFixed(1)} s late` : null,
          wait: {
            text:
              line.first_shown_s === null
                ? "no word of it shown right"
                : `appeared ${line.first_shown_s.toFixed(1)} s after it was said${line.slow ? ", past First shown's limit" : ""}`,
            slow: line.slow || line.first_shown_s === null,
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
    credits: layered(
      inside.flatMap(({ moment, at }) => {
        if (moment.credited === null) {
          return [];
        }
        const { start, end, voice } = moment.credited;
        const turn = { from: onAnswerKey(clip, start), to: onAnswerKey(clip, end) };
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
  };
}

// The key of a Heard block, the Live line numbered `line`.
const heardKey = (line: number) => `heard ${line}`;
// The key of an Intestines moment: its time, lane, label and explanation, as two can share a time and a label.
const insideKey = (moment: KeptMoment) => `inside ${moment.at} ${moment.lane} ${moment.label} ${moment.explanation}`;

// The least a block of what was shown or heard is given, in seconds, so a moment still takes room. Guessed.
const LEAST_BLOCK = 0.3;

// The At panel at a moment: each turn being said; each line just shown on the phone, its wait to appear said and
// whether slow, and, when its voice is another speaker's, that said; and each Intestines moment near it, in time order.
// Each is lit while any block keyed `litBy` is selected.
export interface AtShown {
  readonly saying: readonly {
    readonly speaker: string;
    readonly words: readonly SaidWord[];
    readonly litBy: readonly string[];
  }[];
  readonly showing: readonly {
    readonly voice: string;
    readonly speaker: string | undefined;
    readonly words: string;
    readonly wait: { readonly text: string; readonly slow: boolean };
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
// How near the playhead, in seconds, an Intestines moment is told in the At panel. Guessed.
export const INSIDE_NEAR = 2;

function atPanelOf(timeline: HearingTimeline, inside: ReturnType<typeof insideOf>, at: number): AtShown {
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

// The Hearing timeline's row labels' width, in px; and its zooms, in px a second, the first about 20 s across a timeline
// beside the other columns on a 1800 px window. Guessed.
export const TIMELINE_LABELS = 112;
export const ZOOMS = [12, 20, 34, 55, 90, 150, 240] as const;
export const FIRST_ZOOM = 2;

// The Hearing timeline `width` px wide, labels and all, at `pxPerSecond`, showing the Answer key's second `view` under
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

// The Answer key's second a drag of the timeline `moved` px right, begun at `from`, scrubs to: earlier, never before 0.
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
