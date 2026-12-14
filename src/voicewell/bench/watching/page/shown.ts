// Watching's data half: what Watching shows of a run, and of a saved Test clip at a moment, with no drawing in it, so it
// can be tested without a browser.

import type { ShownWord } from "../../../../../phone_page/src/phone_link";
import { next, opened, type Screen, type Step } from "../../../../../phone_page/src/pure_piece";
import {
  type Flag,
  type Moment as KeptMoment,
  type Lane,
  MEANING_STRAYED_PAST,
  type Received,
  type ScoredMeasure,
  type ScoredRow,
  type ShownFigure,
  SLOW_TO_APPEAR_PAST_S,
  type Watched,
  type WatchedClip,
  type WatchedPhone,
  type WatchedStretch,
  type WholeRunMark,
  type WrongWord,
} from "./watching_file";

// A moment drawn in a lane: one the Bench side kept, or one of the Sent to Phone lane, drawn from what a Phone received.
export type Moment = Omit<KeptMoment, "lane"> & { readonly lane: Lane | "Sent to Phone" };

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

// Whether a Flag is on the after side alone, on both, or on the before side alone, in the order listed.
export type Status = Flag["status"];
const STATUSES: readonly Status[] = ["new", "still there", "fixed"];

// A Flag as listed: when, at the moment of the clip or stretch it is in; where and when, said; and what was said
// beside what the phone showed, the after side's or, for a Flag fixed, the before side's.
export interface ShownFlag {
  readonly flag: Flag;
  readonly at: number;
  readonly where: string;
  readonly text: string;
}

// `flag` as listed: on Hearing, its moment timed on its Test clip's first Phone's Recording, as either side played it;
// on Translation, when its Clause first showed in its stretch, and where by its Test meeting's clock.
function listed(watched: Watched, flag: Flag): ShownFlag {
  const text = `${flag.said} → ${shownText((flag.status === "fixed" ? flag.before : flag.after) ?? "")}`;
  if (watched.route === "translation") {
    const stretch = [...watched.after.stretches, ...watched.before.stretches].find(
      ({ place }) => place === flag.place,
    ) as WatchedStretch;
    return { flag, at: flag.to_s, where: `${stretch.meeting} · ${clock(stretch.from_s + flag.to_s)}`, text };
  }
  const clip = [...watched.after.clips, ...watched.before.clips].find(({ name }) => name === flag.place);
  const at = sessionAt((clip as WatchedClip).phones[0] as WatchedPhone, flag.from_s);
  return { flag, at, where: `${flag.place} · ${clock(at)}`, text };
}

// What a side showed in a Flag's place, said plainly.
function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

// The Flags column, the run's Flags with a status `showing`: the title bar's counts of every Flag by status; and one
// group per kind, the worst first, most new then most in all, it alone open at first; new first within each, then by time.
export function flagsShown(
  watched: Watched,
  showing: ReadonlySet<Status>,
): {
  readonly counts: Readonly<Record<Status, number>>;
  readonly groups: readonly {
    readonly kind: Flag["kind"];
    readonly newCount: number;
    readonly open: boolean;
    readonly flags: readonly ShownFlag[];
  }[];
} {
  const counts = { new: 0, "still there": 0, fixed: 0 };
  for (const flag of watched.flags) {
    counts[flag.status] += 1;
  }
  const shown = watched.flags.filter((flag) => showing.has(flag.status));
  const groups = [...new Set(shown.map((flag) => flag.kind))]
    .map((kind) => {
      const flags = shown
        .filter((flag) => flag.kind === kind)
        .map((flag) => listed(watched, flag))
        .sort(
          (one, other) => STATUSES.indexOf(one.flag.status) - STATUSES.indexOf(other.flag.status) || one.at - other.at,
        );
      return { kind, newCount: flags.filter(({ flag }) => flag.status === "new").length, flags };
    })
    .sort((one, other) => other.newCount - one.newCount || other.flags.length - one.flags.length);
  return { counts, groups: groups.map((group, place) => ({ ...group, open: place === 0 })) };
}

// A Flag's card on `route`: its status and kind; what was really said, or its English; and what each side showed in its
// place, on Hearing before then after, on Translation the Korean after then before.
export function flagCard(
  flag: Flag,
  route: Watched["route"],
): {
  readonly title: string;
  readonly said: string;
  readonly showed: readonly (readonly [string, string])[];
} {
  const title = `${flag.status.toUpperCase()} · ${flag.kind}`;
  if (route === "translation") {
    const korean = (side: string | null) => side ?? "no Clause said like it";
    return {
      title,
      said: flag.said,
      showed: [
        ["Korean after", korean(flag.after)],
        ["Korean before", korean(flag.before)],
      ],
    };
  }
  const shown = (side: string | null) => (side === null ? "no such turn played" : shownText(side));
  return {
    title,
    said: flag.said,
    showed: [
      ["Before the change", shown(flag.before)],
      ["After the change", shown(flag.after)],
    ],
  };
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

// How near a tick, in px, the pointer must come for the slider to snap to it; how far from the handle's middle, in px
// across and up or down, the handle keeps the pointer for dragging. Both guessed, as the prototype had them.
const TICK_REACH = 9;
const HANDLE_REACH = { across: 11, upOrDown: 10 };

// The tick `pointer` hovers on a slider `width` px wide, `pointer` in px from its left end and its track's middle: the
// nearest within reach, the first of ticks together; or null, far from every tick or inside the handle at `handleShare` %.
export function tickHovered<Tick extends { readonly share: number }>(
  ticked: readonly Tick[],
  pointer: { readonly x: number; readonly y: number },
  width: number,
  handleShare: number,
): Tick | null {
  const across = (share: number) => Math.abs((share / 100) * width - pointer.x);
  if (across(handleShare) < HANDLE_REACH.across && Math.abs(pointer.y) < HANDLE_REACH.upOrDown) {
    return null;
  }
  let nearest: Tick | null = null;
  for (const tick of ticked) {
    if (across(tick.share) < (nearest === null ? TICK_REACH : across(nearest.share))) {
      nearest = tick;
    }
  }
  return nearest;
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

// The Whole run panel: its heading, how many figures got better, worse and stayed about the same, as the run's comparison
// judged them; and the figures, a group for each row, or one with no row on a route with none.
export function wholeRun(watched: Watched): {
  readonly heading: string;
  readonly groups: readonly { readonly row: string | null; readonly marks: readonly WholeRunMark[] }[];
} {
  const marks = watched.whole_run;
  const counted = (moved: WholeRunMark["moved"]) => marks.filter((mark) => mark.moved === moved).length;
  return {
    heading: `${counted("better")} better · ${counted("worse")} worse · ${counted("about the same")} about the same`,
    groups: [...new Set(marks.map((mark) => mark.row))].map((row) => ({
      row,
      marks: marks.filter((mark) => mark.row === row),
    })),
  };
}

// The Who is who key of a Test clip: each voice shown, in number order, with the speaker it was and the other voices of
// that speaker when split; each speaker never shown; and each whose words showed only as other people's voices.
export function whoIsWho(clip: WatchedClip): {
  readonly voices: readonly { readonly voice: string; readonly speaker: string; readonly split: string }[];
  readonly neverShown: readonly string[];
  readonly shownUnderOthers: readonly string[];
} {
  const named = (voice: string) => `V${voice.slice(1)}`;
  const numbered = (voice: string) => Number(voice.split(" ").at(-1));
  const voices = clip.who_is_who
    .flatMap(({ speaker, voices }) =>
      voices.map((voice) => {
        const others = voices.filter((other) => other !== voice).sort((one, other) => numbered(one) - numbered(other));
        return {
          voice: named(voice),
          speaker,
          split: others.length === 0 ? "" : `split: same person as ${others.map(named).join(" and ")}`,
        };
      }),
    )
    .sort((one, other) => numbered(one.voice) - numbered(other.voice));
  const unvoiced = clip.who_is_who.filter(({ voices }) => voices.length === 0);
  return {
    voices,
    neverShown: unvoiced.filter(({ words_shown }) => words_shown === 0).map(({ speaker }) => speaker),
    shownUnderOthers: unvoiced.filter(({ words_shown }) => words_shown > 0).map(({ speaker }) => speaker),
  };
}

// The iPhone 14 Pro's screen, in points, whose shape the phone keeps at any width.
const PHONE = { width: 393, height: 852 };
// The Flags column's width at first, and the least and most it can be dragged to, in px. Guessed.
const FLAGS_COLUMN = { first: 310, least: 180, most: 600 };
// The least the phone can be dragged to, in px, still readable. Guessed.
const LEAST_PHONE = 140;
// A column handle's width, in px.
const HANDLE = 10;

// The three columns at the columns' `height`, in px, the Flags column and the phone each as dragged, or null until
// dragged or once reset: the columns' widths, the third taking the rest, and the phone's size, which keeps its shape.
export function layout(
  flags: number | null,
  phone: number | null,
  height: number,
): { readonly columns: string; readonly phone: { readonly width: number; readonly height: number } } {
  const fullHeight = (height * PHONE.width) / PHONE.height;
  const width = phone === null ? fullHeight : Math.max(LEAST_PHONE, Math.min(fullHeight, phone));
  const list = flags === null ? FLAGS_COLUMN.first : Math.max(FLAGS_COLUMN.least, Math.min(FLAGS_COLUMN.most, flags));
  return {
    columns: `${list}px ${HANDLE}px ${width}px ${HANDLE}px minmax(0, 1fr)`,
    phone: { width, height: (width * PHONE.height) / PHONE.width },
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

// What Who said it says of a Join: two Temporary voices found to be one person.
const isJoin = (moment: Moment) => moment.lane === "Who said it" && moment.label === "voices joined";

// A lane as Watching shows it to one Phone: its chips, each in its row with when the next in that row starts, and
// whether it marks a Join; its bars,
// each in its row; how many rows of each; and every other Phone's marks, its moments as bars of no length, each on its
// Phone's thin grey line, one per other Phone, in `greyLines`' order, unless no other Phone has a mark in it.
interface LaneShown {
  readonly lane: Moment["lane"];
  readonly chips: readonly {
    readonly moment: Moment;
    readonly row: number;
    readonly next: number | undefined;
    readonly joined: boolean;
  }[];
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
        chips: inLane.map((moment, index) => ({
          moment,
          ...(rows[index] as (typeof rows)[number]),
          joined: isJoin(moment),
        })),
        bars: bars.map((bar, index) => ({ bar, row: rowsOfBars[index] ?? 0 })),
        barRows: Math.max(0, ...rowsOfBars.map((row) => row + 1)),
        chipRows: Math.max(0, ...rows.map(({ row }) => row + 1)),
        others,
        greyLines: others.length > 0 ? clip.phones.map((each) => each.name).filter((name) => name !== phone) : [],
      };
    });
  return {
    screenAt: (phone, session) => screenAt(shown[phone] ?? [], session),
    lanes,
    end: Math.max(
      0,
      ...kept.map(({ at }) => at),
      ...clip.phones.flatMap(({ received }) => received.map(({ at }) => at)),
    ),
  };
}

// How many of the Intestines' moments nearest the playhead the "What happened around" box shows.
const AROUND = 3;

// The "What happened around" box at the session's moment `at`, the Phone named `phone` watched: its heading, and the
// Intestines' moments nearest it, of that Phone or the whole session, in the order they happened, words heard left out.
export function happenedAround(
  clip: WatchedClip,
  phone: string,
  at: number,
): { readonly heading: string; readonly moments: readonly Moment[] } {
  const nearest = clip.intestines
    .filter((moment) => moment.live_line == null && isWatched(moment, phone))
    .map((moment, place) => ({ moment, place }))
    .sort((one, other) => Math.abs(one.moment.at - at) - Math.abs(other.moment.at - at) || one.place - other.place)
    .slice(0, AROUND)
    .sort((one, other) => one.place - other.place);
  return { heading: `What happened around ${clock(at)}`, moments: nearest.map(({ moment }) => moment) };
}

// The Hearing timeline's rows, each on the Answer key's clock, the first Phone's Recording: the Answer key's turns, as
// really said; each line's wait from said to first shown, slow past First shown's limit; each line the Phone showed,
// under its voice; and a band for each word said wrong.
export function hearingTimeline(clip: WatchedClip): {
  readonly reallySaid: readonly { speaker: string; words: string; start: number; end: number }[];
  readonly delay: readonly { start: number; end: number; text: string; slow: boolean }[];
  readonly phoneShowed: readonly { voice: string; words: string; start: number; end: number }[];
  readonly wentWrong: readonly { kind: WrongWord["kind"]; start: number; end: number; text: string }[];
} {
  return {
    reallySaid: clip.answer_key.map((turn) => ({
      speaker: turn.speaker,
      words: turn.words.map((word) => word.text).join(" "),
      start: turn.start_s,
      end: turn.end_s,
    })),
    delay: clip.lines.flatMap((line) =>
      line.first_shown_s === null
        ? []
        : [
            {
              start: line.end_s,
              end: line.end_s + line.first_shown_s,
              text: `+${line.first_shown_s.toFixed(1)} s`,
              slow: line.slow,
            },
          ],
    ),
    phoneShowed: clip.lines.map((line) => ({
      voice: line.voice.charAt(0).toUpperCase() + line.voice.slice(1),
      words: line.words,
      start: line.start_s,
      end: line.end_s,
    })),
    wentWrong: clip.wrong_words.map((word) => ({
      kind: word.kind,
      start: word.start_s,
      end: word.end_s,
      text:
        word.kind === "missed"
          ? `"${word.said}" missed`
          : word.kind === "misheard"
            ? `"${word.said}" shown as "${word.shown}"`
            : `"${word.said}" shown as ${word.voice}'s`,
    })),
  };
}

// The Hearing timeline's scale, in px a second, and its row labels' column with the gap after it, in px. Guessed.
const TIMELINE_SCALE = 34;
export const TIMELINE_LABELS = 132;

// Where the Answer key's second `seconds` is drawn across the Hearing timeline, in px, none left of 0:00.
export const timelineX = (seconds: number) => TIMELINE_LABELS + Math.max(0, seconds) * TIMELINE_SCALE;

// The Hearing timeline at the Answer key's second `at`, as long as `end` and `visible` px wide, labels and all: where
// its playhead is drawn, never left of 0:00 and so never over the labels; how far it is scrolled, to keep the playhead
// centred right of the labels once past their half; and how wide it is, so it can stay centred to its end.
export function timelineView(
  at: number,
  end: number,
  visible: number,
): { readonly playhead: number; readonly scroll: number; readonly width: number } {
  const playhead = timelineX(at);
  const centre = (TIMELINE_LABELS + visible) / 2;
  return {
    playhead,
    scroll: Math.max(0, playhead - centre),
    width: TIMELINE_LABELS + end * TIMELINE_SCALE + (visible - TIMELINE_LABELS) / 2,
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

// What the panel's foot says of the moment `picked`, at the lanes' moment `at`.
export function explanation(picked: Moment | null, at: number): string {
  return picked === null
    ? "Click a moment to see what happened and why."
    : `${picked.at > at ? "Coming, not yet: " : ""}${picked.at.toFixed(1)} s · ${picked.lane} · ${picked.phone ?? "the whole session"}: ${picked.explanation}`;
}

// The title bar's route switch: only the route the run played, as a run plays one.
export function routesPlayed(watched: Watched): readonly string[] {
  return [watched.route === "hearing" ? "Hearing" : "Translation"];
}

// What the title bar's picker says until something is picked.
export function pickerPrompt(watched: Watched): string {
  return watched.route === "hearing" ? "Or just watch a clip…" : "Or just watch a stretch…";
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
// The Meaning score of a Clause that kept its meaning, guessed; and the most of one a little off, past which it is
// flagged as strayed: lower is better, about 0 to 25.
const MEANING_KEPT = 2;
const MEANING_A_LITTLE_OFF = MEANING_STRAYED_PAST;
const DRIFT_SAID: Readonly<Record<Judged, string>> = { green: "kept", amber: "a little off", red: "strayed" };

// One Clause's row of the Translation panel at a moment: its English; its Korean, or • • • while said but not yet on
// the phone; whether it was said by then; its "Took to appear" bar, as a percentage of the scale; its wait said; and
// its Meaning score, judged in words and given.
export interface ClauseRow {
  readonly english: string;
  readonly korean: string;
  readonly said: boolean;
  readonly bar: { readonly width: number; readonly colour: Judged; readonly fades: boolean };
  readonly wait: { readonly text: string; readonly slow: boolean };
  readonly drift: { readonly words: string; readonly colour: Judged; readonly score: string };
}

// A Translation stretch as Watching shows it: worked out once, then asked at each moment, in seconds of the stretch.
export interface StretchShown {
  // The reader's screen at `at`.
  readonly screenAt: (at: number) => Screen;
  // Each Clause's row at `at`, in the order said, and the row the now line is drawn under, -1 above them all.
  readonly rowsAt: (at: number) => { readonly rows: readonly ClauseRow[]; readonly nowAfter: number };
  // The stretch's end, or the last moment its reader was sent a message, whichever is later.
  readonly end: number;
}

// The Phone's state a reader's Phone was let in with, so it shows the Bubbles it was sent.
const LET_IN: Received = { at: Number.NEGATIVE_INFINITY, message: { kind: "guests_phone", audio_path: "/audio" } };

export function stretchShown(stretch: WatchedStretch): StretchShown {
  const shown = screens([LET_IN, ...stretch.received]);
  const rowsAt = (at: number) => {
    const rows = stretch.clauses.map((clause): ClauseRow => {
      const said = clause.said_s <= at;
      const waiting = said && at < clause.shown_s;
      const lag = clause.lag_s;
      const drift = judged(clause.meaning_score, MEANING_KEPT, MEANING_A_LITTLE_OFF);
      return {
        english: clause.english,
        korean: waiting ? "• • •" : clause.korean,
        said,
        bar: {
          width: (Math.min(lag, TOOK_TO_APPEAR_SCALE) / TOOK_TO_APPEAR_SCALE) * 100,
          colour: judged(lag, QUICK, SLOW),
          fades: lag > TOOK_TO_APPEAR_SCALE,
        },
        wait: { text: `${lag.toFixed(1)} s`, slow: lag > SLOW },
        drift: { words: DRIFT_SAID[drift], colour: drift, score: clause.meaning_score.toFixed(1) },
      };
    });
    return { rows, nowAfter: rows.findLastIndex((row) => row.said) };
  };
  return {
    screenAt: (at) => screenAt(shown, at),
    rowsAt,
    end: Math.max(stretch.to_s - stretch.from_s, ...stretch.received.map(({ at }) => at)),
  };
}

// `words` as one line of text, a Guessed word in square brackets, as a Phone shows it marked guessed.
function textOf(words: readonly ShownWord[]): string {
  return words.map((word) => (word.kind === "guessed" ? `[${word.text}]` : word.text)).join(" ");
}
