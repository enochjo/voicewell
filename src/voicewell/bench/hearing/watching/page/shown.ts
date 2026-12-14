// Watching's data half: what Watching shows of a saved Test clip at a moment, with no drawing in it, so it can be
// tested without a browser.

import type { ShownWord } from "../../../../../../phone_page/src/phone_link";
import { next, opened, type Screen, type Step } from "../../../../../../phone_page/src/pure_piece";
import type {
  Moment as KeptMoment,
  Lane,
  Received,
  ScoredMeasure,
  ScoredRow,
  ShownFigure,
  Watched,
  WatchedClip,
  WatchedPhone,
} from "./watching_file";

// A moment drawn in a lane: one the Bench side kept, or one of the Sent to Phone lane, drawn from what a Phone received.
export type Moment = Omit<KeptMoment, "lane"> & { readonly lane: Lane | "Sent to Phone" };

// A Test clip of the side, as the drop-down offers it.
export interface Choice {
  readonly value: string;
  readonly text: string;
  readonly watched: WatchedClip;
}

// The drop-down of every Test clip the side played, a group for each situation; nothing until the side arrives.
export function menu(
  watched: Watched | null,
): readonly { readonly label: string; readonly choices: readonly Choice[] }[] {
  const clips = watched?.clips ?? [];
  return [...new Set(clips.map((clip) => clip.situation))].map((situation) => ({
    label: situation,
    choices: clips
      .filter((clip) => clip.situation === situation)
      .map((clip) => ({ value: clip.name, text: clip.name, watched: clip })),
  }));
}

// The page's heading: which run, which side of it, and, for a before side kept from an earlier run, which.
export function heading(watched: Watched): string {
  const kept = watched.kept_from === null ? "" : `, kept from run ${watched.kept_from}`;
  return `Run ${watched.run}, ${watched.side} side${kept}: the plan ${watched.plan}, played ${watched.started.slice(0, 16).replace("T", " ")}`;
}

// The second of `phone`'s Recording heard at the session's moment `session`, negative before its tap, and back. The
// Answer key is on the first Phone's Recording.
export function recordingAt(phone: WatchedPhone, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: WatchedPhone, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

// The Answer key at the session's moment `session`, timed on the first Phone's Recording: each line, its True speaker and
// words, whether it had begun and is still being said; and `current`, the line last begun, or -1.
export function answerKeyAt(
  clip: WatchedClip,
  session: number,
): {
  readonly current: number;
  readonly lines: readonly {
    readonly start: number;
    readonly speaker: string;
    readonly said: string;
    readonly begun: boolean;
    readonly lit: boolean;
  }[];
} {
  const at = recordingAt(clip.phones[0] as WatchedPhone, session);
  const current = clip.answer_key.findLastIndex((line) => line.start_s <= at);
  return {
    current,
    lines: clip.answer_key.map((line, index) => ({
      start: line.start_s,
      speaker: line.speaker,
      said: line.words.map((word) => word.text).join(" "),
      begun: line.start_s <= at,
      lit: index === current && at <= line.end_s,
    })),
  };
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

// Every lane, top to bottom in the order the work flows; Sent to Phone is drawn from what each Phone received. A
// record, so a Lane left out fails the build rather than going undrawn.
const EVERY_LANE: Readonly<Record<Moment["lane"], null>> = {
  Hearing: null,
  "Who said it": null,
  Lines: null,
  Cleanup: null,
  Translation: null,
  "Sent to Phone": null,
};
const LANES = Object.keys(EVERY_LANE) as Moment["lane"][];
// Each moment's row is packed once per clip at this fixed scale, 16 s across 800 px, so rows never move as time does.
const PACKED_SECONDS_PER_PX = 16 / 800;
// The most rows of chips, and of bars, a lane grows, so all six fit the panel; one past them shares the last row, a
// chip's neighbour there shortened to make room, a bar drawn over the one before.
const MOST_ROWS = 3;

// The watched Phone's own, or the whole session's: drawn in full, the rest as thin grey ticks, a line per Phone.
const isWatched = (each: { readonly phone: string | null }, phone: string) =>
  each.phone === null || each.phone === phone;

// What a moment's chip says.
export const chipText = (moment: Moment) => (moment.phone === null ? "" : `${moment.phone} `) + moment.label;

// Each moment's row in its lane, and when the next moment in that row starts, if one does: the first row free by the
// moment's time, a row free again once its chip ends at the packing scale.
function packed(moments: readonly Moment[]): { readonly row: number; readonly next: number | undefined }[] {
  const rows: number[] = [];
  const ends: number[] = [];
  for (const moment of moments) {
    let row = ends.findIndex((end) => end <= moment.at);
    if (row < 0) {
      row = Math.min(ends.length, MOST_ROWS - 1);
    }
    const pixels = Math.min(200, chipText(moment).length * 7 + 14);
    ends[row] = moment.at + (pixels + 8) * PACKED_SECONDS_PER_PX;
    rows.push(row);
  }
  return rows.map((row, index) => ({
    row,
    next: moments.find((_, later) => later > index && rows[later] === row)?.at,
  }));
}

// A Live line as a Phone was sent it, from its first words until it ended: each message that grew it, then its end,
// each a moment, so a click on the bar explains the one at the now-line.
export interface LiveBar {
  readonly start: number;
  readonly end: number;
  readonly sends: readonly Moment[];
  // The Phone that heard it, for a Hearing bar, one Phone's beats that fed one Live line; else the Phone sent it.
  readonly phone: string;
  // Its end, if it was sent one.
  readonly ended?: Moment | undefined;
}
interface SentToPhone {
  readonly bars: readonly LiveBar[];
  readonly moments: readonly Moment[];
}

// The Sent to Phone lane: every Phone's sends, in time order, built from the very messages each screen was fed, so it
// agrees with the screens.
function sentToPhones(phones: readonly WatchedPhone[]): SentToPhone {
  const each = phones.map(sentToPhone);
  return {
    bars: each.flatMap((sent) => sent.bars).sort((one, other) => one.start - other.start),
    moments: each.flatMap((sent) => sent.moments).sort((one, other) => one.at - other.at),
  };
}

// The Sent to Phone lane of `phone` alone.
function sentToPhone(phone: WatchedPhone): SentToPhone {
  const lines = new Map<number, Moment[]>();
  const worded = new Set<Moment>();
  const ends = new Map<number, Moment>();
  const moments: Moment[] = [];
  const said = (at: number, label: string, explanation: string): Moment => ({
    at,
    lane: "Sent to Phone",
    phone: phone.name,
    label,
    explanation,
    live_line: null,
  });
  for (const { at, message } of phone.received) {
    const sent = message;
    switch (sent.kind) {
      case "live_line": {
        const sends = lines.get(sent.id) ?? [];
        lines.set(sent.id, sends);
        const words = textOf([...sent.final, ...sent.provisional]);
        // A Live line is sent before its first word, and a later send can take all its words back.
        const tookBack = sends.some((each) => worded.has(each));
        if (words === "") {
          sends.push(
            said(
              at,
              tookBack ? "words taken back" : "no words yet",
              `Live line ${sent.id} was sent with no words` +
                (tookBack ? ", all it had taken back" : ", none heard yet") +
                ": the Phone shows listening dots.",
            ),
          );
        } else {
          const send = said(
            at,
            `"${words}"`,
            `Live line ${sent.id} was sent its words so far: "${textOf(sent.final)}" settled` +
              (sent.provisional.length === 0
                ? "."
                : `, and "${textOf(sent.provisional)}" still a guess that may change.`),
          );
          worded.add(send);
          sends.push(send);
        }
        break;
      }
      case "live_line_ended": {
        const end = said(at, "ended", `Live line ${sent.id} ended: the Phone stops showing it as still being said.`);
        ends.set(sent.id, end);
        lines.get(sent.id)?.push(end);
        break;
      }
      case "hosts_phone":
      case "guests_phone":
        moments.push(said(at, "joined", "The session told the Phone it had joined, and where to send its Recording."));
        break;
      case "line_saved":
        moments.push(
          said(
            at,
            `Saved line ${sent.id}`,
            `Saved line ${sent.id} was sent, from Live line ${sent.live_line}: Voice ${sent.voice} said "${textOf(sent.words)}".`,
          ),
        );
        break;
      case "voice_changed":
        moments.push(
          said(
            at,
            `Voice ${sent.was} → Voice ${sent.voice}`,
            `The lines shown as Voice ${sent.was} are now shown as Voice ${sent.voice}.`,
          ),
        );
        break;
      case "voice_named":
        moments.push(
          said(
            at,
            `Voice ${sent.voice} named ${sent.name}`,
            `Voice ${sent.voice}'s lines now show the name ${sent.name}.`,
          ),
        );
        break;
      case "corrected":
        moments.push(
          said(
            at,
            "corrected",
            `A join of two voices renamed ${sent.lines.length} lines and made ${sent.bubbles.length} Bubbles, just ` +
              "sent again, one with another; the Phone highlights those Bubbles for about 2 seconds.",
          ),
        );
        break;
      case "bubble":
        moments.push(
          said(at, `Bubble ${sent.id}`, `Bubble ${sent.id} was sent, translated: "${textOf(sent.translated)}".`),
        );
        break;
      case "bubble_ended":
        moments.push(
          said(at, `Bubble ${sent.id} ended`, `Bubble ${sent.id} ended: the Phone stops showing it as growing.`),
        );
        break;
      default:
        // A message kind the Phone link gains fails the build here until the lane can show it.
        sent satisfies never;
    }
  }
  // A Live line never ended still shows, at least half a second wide.
  const bars = [...lines].map(([id, sends]) => {
    const start = (sends[0] as Moment).at;
    const end = Math.max(start + 0.5, (sends.at(-1) as Moment).at);
    return { start, end, sends, phone: phone.name, ended: ends.get(id) };
  });
  return { bars, moments };
}

// The Hearing bars, one per Phone and Live line its beats fed.
function hearingBars(moments: readonly Moment[]): LiveBar[] {
  const byPhone = new Map<string, Map<number, Moment[]>>();
  for (const moment of moments) {
    if (moment.lane === "Hearing" && moment.phone !== null && moment.live_line != null) {
      const lines = byPhone.get(moment.phone) ?? new Map<number, Moment[]>();
      byPhone.set(moment.phone, lines);
      lines.set(moment.live_line, [...(lines.get(moment.live_line) ?? []), moment]);
    }
  }
  return [...byPhone].flatMap(([phone, lines]) =>
    [...lines.values()].map((beats) => {
      const start = (beats[0] as Moment).at;
      return { start, end: (beats.at(-1) as Moment).at + 0.5, sends: beats, phone };
    }),
  );
}

// Each bar's row: the first row free by its start.
function barRows(bars: readonly LiveBar[]): number[] {
  const ends: number[] = [];
  return bars.map((bar) => {
    let row = ends.findIndex((end) => end <= bar.start);
    if (row < 0) {
      row = Math.min(ends.length, MOST_ROWS - 1);
    }
    ends[row] = bar.end;
    return row;
  });
}

// A lane as Watching shows it to one Phone: its chips, each in its row with when the next in that row starts; its bars,
// each in its row; how many rows of each; and every other Phone's marks, its moments as bars of no length, each on its
// Phone's thin grey line, one per other Phone, in `greyLines`' order, unless no other Phone has a mark in it.
interface LaneShown {
  readonly lane: Moment["lane"];
  readonly chips: readonly { readonly moment: Moment; readonly row: number; readonly next: number | undefined }[];
  readonly bars: readonly { readonly bar: LiveBar; readonly row: number }[];
  readonly barRows: number;
  readonly chipRows: number;
  readonly others: readonly LiveBar[];
  readonly greyLines: readonly string[];
}

// A Test clip as Watching shows it: worked out once, then asked at each moment.
export interface ClipShown {
  // The Phone page's screen of the Phone numbered `phone`, Phone 1 first, at the session's moment `session`.
  readonly screenAt: (phone: number, session: number) => Screen;
  // Each lane, top to bottom, as the Phone named `phone` is watched.
  readonly lanes: (phone: string) => readonly LaneShown[];
  // The session's end, the same whichever Phone is watched: the last moment any Phone received a message, such as the
  // Voice names given at the end, or the Intestines kept one.
  readonly end: number;
  // The moment a step of `by` lands on from the session's moment `now`, as the Phone named `phone` is watched: the
  // next or previous chip, or a bar's first moment, from `picked` if playback is still on it; undefined past the ends.
  readonly step: (phone: string, picked: Moment | null, now: number, by: 1 | -1) => Moment | undefined;
}

export function clipShown(clip: WatchedClip): ClipShown {
  const shown = clip.phones.map((phone) => screens(phone.received));
  const sent = sentToPhones(clip.phones);
  const kept = clip.intestines;
  const lanes = (phone: string) =>
    LANES.map((lane) => {
      const toPhone = lane === "Sent to Phone";
      // Words heard are drawn as Hearing bars, not chips.
      const everyMoment = toPhone
        ? sent.moments
        : kept.filter((moment) => moment.lane === lane && moment.live_line == null);
      const everyBar = toPhone ? sent.bars : lane === "Hearing" ? hearingBars(kept) : [];
      const inLane = everyMoment.filter((each) => isWatched(each, phone));
      const bars = everyBar.filter((each) => isWatched(each, phone));
      const others: LiveBar[] = [
        ...everyBar.filter((each) => !isWatched(each, phone)),
        ...everyMoment
          .filter((each) => !isWatched(each, phone))
          .map((each) => ({ start: each.at, end: each.at, sends: [each], phone: each.phone as string })),
      ];
      const rowsOfBars = barRows(bars);
      const rows = packed(inLane);
      return {
        lane,
        chips: inLane.map((moment, index) => ({ moment, ...(rows[index] as (typeof rows)[number]) })),
        bars: bars.map((bar, index) => ({ bar, row: rowsOfBars[index] ?? 0 })),
        barRows: Math.max(0, ...rowsOfBars.map((row) => row + 1)),
        chipRows: Math.max(0, ...rows.map(({ row }) => row + 1)),
        others,
        greyLines: others.length > 0 ? clip.phones.map((each) => each.name).filter((name) => name !== phone) : [],
      };
    });
  // The moments a step can land on, in time order: each chip drawn, and each of the watched Phone's bars' first
  // moment, a bar being one step; other Phones' ticks are skipped.
  const steppable = (phone: string) =>
    [
      ...kept.filter((each) => each.live_line == null),
      ...sent.moments,
      ...[...hearingBars(kept), ...sent.bars].map((bar) => bar.sends[0] as Moment),
    ]
      .filter((each) => isWatched(each, phone))
      .sort((one, other) => one.at - other.at);
  return {
    screenAt: (phone, session) => screenAt(shown[phone] ?? [], session),
    lanes,
    end: Math.max(
      0,
      ...kept.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
    step: (phone, picked, now, by) => {
      const moments = steppable(phone);
      const index = picked !== null && Math.abs(picked.at - now) < 0.01 ? moments.indexOf(picked) : -1;
      if (index >= 0) {
        return moments[index + by];
      }
      return by > 0 ? moments.find((each) => each.at > now) : moments.findLast((each) => each.at < now);
    },
  };
}

// A bar at the lanes' moment `at`: how much of it is done, as a percentage; the moment it shows then, which a click
// explains; and its words then, the message sent by then, not its end.
export function barAt(
  lane: Moment["lane"],
  bar: LiveBar,
  at: number,
): { readonly done: number; readonly shownNow: Moment; readonly label: string } {
  const done = Math.min(100, Math.max(0, ((at - bar.start) / (bar.end - bar.start)) * 100));
  const shownNow = bar.sends.findLast((send) => send.at <= at) ?? (bar.sends[0] as Moment);
  const words = bar.sends.findLast((send) => send.at <= at && send !== bar.ended) ?? bar.sends[0];
  const label = lane === "Hearing" ? `${bar.phone} heard: "${words?.label}"` : `${bar.phone} ${words?.label}`;
  return { done, shownNow, label };
}

// One Measure of a Test clip: what it means, its limit as said or null for none, and its figures in each row, headed by
// the row's heading in row order, each marked if past that limit.
export interface ScoreShown {
  readonly measure: string;
  readonly meaning: string;
  readonly limit: string | null;
  readonly byRow: readonly { readonly row: string; readonly figures: readonly ShownFigure[] }[];
}

// A Test clip's rows, the picked Moments' first, each with its heading and its words and turns counted; its headline,
// the Measures shown first; and every Measure with all its figures.
export function scoresShown(clip: WatchedClip): {
  readonly rows: readonly { readonly name: string; readonly heading: string; readonly counted: string }[];
  readonly headline: readonly ScoreShown[];
  readonly every: readonly ScoreShown[];
} {
  const heading = (row: ScoredRow) => row.row.charAt(0).toUpperCase() + row.row.slice(1);
  // Every row holds the same Measures in the same order.
  const byMeasure = (of: (row: ScoredRow) => readonly ScoredMeasure[]) =>
    of(clip.scores[0] as ScoredRow).map(({ name, meaning, limit }, index) => ({
      measure: name,
      meaning,
      limit,
      byRow: clip.scores.map((row) => ({ row: heading(row), figures: (of(row)[index] as ScoredMeasure).figures })),
    }));
  return {
    rows: clip.scores.map((row) => ({
      name: row.row,
      heading: heading(row),
      counted: `${row.wrong_words} wrong of ${row.words_said} words said, ${row.turns} turns`,
    })),
    headline: byMeasure((row) => row.headline),
    every: byMeasure((row) => row.measures),
  };
}

// The session's moment `seconds` as the player's clock shows it, in minutes and seconds, such as 1:05; 0:00 before the
// session starts.
export function clock(seconds: number): string {
  const shown = Math.max(0, seconds);
  return `${Math.floor(shown / 60)}:${String(Math.floor(shown % 60)).padStart(2, "0")}`;
}

// The time bar to the session's `end` at its moment `now`, `phone` watched: its length in seconds; the percentages
// striped, before `phone`'s tap, and done by `now`; and what the stripes say, or null for none.
export function sessionBar(
  phone: WatchedPhone,
  now: number,
  end: number,
): { readonly length: number; readonly tapShare: number; readonly nowShare: number; readonly silence: string | null } {
  const tap = sessionAt(phone, 0);
  const length = Math.max(end, 1);
  const share = (at: number) => Math.max(0, Math.min(1, at / length)) * 100;
  const silence =
    share(tap) > 0
      ? `No audio before ${clock(tap)}: ${phone.name} hadn't started recording` +
        (now < tap ? ` · starts in ${Math.ceil(tap - now)} s` : "")
      : null;
  return { length, tapShare: share(tap), nowShare: share(now), silence };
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

// What the panel's foot says of the moment `picked`, at the lanes' moment `at`.
export function explanation(picked: Moment | null, at: number): string {
  return picked === null
    ? "Click a moment to see what happened and why."
    : `${picked.at > at ? "Coming, not yet: " : ""}${picked.at.toFixed(1)} s · ${picked.lane} · ${picked.phone ?? "the whole session"}: ${picked.explanation}`;
}

// `words` as one line of text, a Guessed word in square brackets, as a Phone shows it marked guessed.
function textOf(words: readonly ShownWord[]): string {
  return words.map((word) => (word.kind === "guessed" ? `[${word.text}]` : word.text)).join(" ");
}
