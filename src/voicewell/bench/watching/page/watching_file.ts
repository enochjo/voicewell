// Generated from voicewell.bench.watching_file by `uv run python scripts/watching_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Watching file's definition.

import type { ToPhone } from "../../../../../phone_page/src/phone_link";

/**
 * How one figure of a whole run moved from before to after, as the run's comparison judges it: the row it is of,
 * or None for a route with no rows; its name as said, such as "First shown, typical"; its value on each side with its
 * unit, or none; whether it got better, worse or stayed about the same; and the limit it is held to as said, or None
 * for none.
 */
export interface WholeRunMark {
  readonly row: string | null;
  readonly name: string;
  readonly before: string;
  readonly after: string;
  readonly moved: "better" | "worse" | "about the same";
  readonly limit: string | null;
}

export type FlagKind = "Missed words" | "Misheard" | "Wrong person" | "Voice split" | "Haiku explained instead of translating" | "Left in English" | "Meaning strayed" | "Slow to appear";

export type FlagStatus = "new" | "still there" | "fixed";

/**
 * One thing a run got wrong that a reader would notice: its kind; whether new, still there or fixed; its Test clip
 * or stretch, by picker value, and when on its clock, a Clause from said to first shown; what was really said, by
 * whom, or its English; and what each side showed in its place, flagged there or not, nothing for none, None for a
 * side that played no such turn or said no such Clause.
 */
export interface Flag {
  readonly kind: FlagKind;
  readonly status: FlagStatus;
  readonly place: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly said: string;
  readonly before: string | null;
  readonly after: string | null;
}

/**
 * What Watching shows of a run, whichever route it read: the run folder's name; the run a reused before side was
 * first played in, or None; how each figure of the whole run moved; and the run's Flags, in the order they happened.
 */
export interface WatchedRun {
  readonly run: string;
  readonly kept_from: string | null;
  readonly whole_run: readonly WholeRunMark[];
  readonly flags: readonly Flag[];
}

/**
 * A played side as Watching shows it: the plan it read, and when the side started, as an ISO time.
 */
export interface WatchedSide {
  readonly plan: string;
  readonly started: string;
}

/**
 * Where the session's moments fall in a Phone's Recording, which starts at its tap, on its own clock: the
 * session's moment `t`, in seconds, is its Recording's second
 * `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap.
 */
export interface RecordingClock {
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
}

/**
 * A message a Phone was sent on its text connection, `message`, and `at`, in seconds on the session's clock from
 * the session's start, the moment it arrived, as the Phone looked.
 */
export interface Received {
  readonly at: number;
  readonly message: ToPhone;
}

/**
 * A Phone of a Test clip: where the session's moments fall in its Recording, as its Recording clock says; its
 * name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds on
 * the session's clock.
 */
export interface WatchedPhone extends RecordingClock {
  readonly name: string;
  readonly recording_file: string;
  readonly received: readonly Received[];
}

/**
 * Timed by a human transcriber, in seconds from the start of what it was said in.
 */
export interface Word {
  readonly text: string;
  readonly start_s: number;
  readonly end_s: number;
}

/**
 * One turn, in seconds from the start of what it was said in.
 */
export interface Turn {
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly Word[];
}

/**
 * One figure of a Measure as Watching shows it: its name, such as typical; its value with its unit, or none; and
 * whether it is beyond its Measure's limit.
 */
export interface ShownFigure {
  readonly name: string;
  readonly value: string;
  readonly beyond: boolean;
}

/**
 * One Measure of a row: what it means, said plainly; its figures; and the limit beside them as said, or None for
 * none.
 */
export interface ScoredMeasure {
  readonly name: string;
  readonly meaning: string;
  readonly figures: readonly ShownFigure[];
  readonly limit: string | null;
}

/**
 * One row of a Test clip's scores, the picked Moments or the plain turns beside them: its name, its turns, the
 * words said in them and how many came out wrong; its headline, the Measures Watching shows first, each by its first
 * figure; and every Measure the plan shows, the headline's first. Every row holds the same Measures in one order.
 */
export interface ScoredRow {
  readonly row: string;
  readonly turns: number;
  readonly words_said: number;
  readonly wrong_words: number;
  readonly headline: readonly ScoredMeasure[];
  readonly measures: readonly ScoredMeasure[];
}

/**
 * A word said that a Test clip's reader was shown wrong, as scoring found it: missed, misheard, or shown right as
 * another person's; its Answer key turn, counted from 0; the word as said, cleaned up as scored, and when, on the first
 * Phone's clock; and what was shown in its place and under which voice, nothing and None when missed.
 */
export interface WrongWord {
  readonly kind: "missed" | "misheard" | "wrong person";
  readonly turn: number;
  readonly said: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly shown: string;
  readonly voice: string | null;
}

/**
 * A Saved line a Test clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
 * heard, its first word's start to its last word's end, on the first Phone's clock; its First shown, the typical wait
 * from saying one of its words shown right to that word first showing, or None for none shown right; and whether
 * that is past the limit First shown is held to.
 */
export interface ShownLine {
  readonly voice: string;
  readonly words: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly first_shown_s: number | null;
  readonly slow: boolean;
}

/**
 * An Answer key speaker of a Test clip, as scoring matched them with words free to be any voice's: each Temporary
 * voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
 * were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown.
 */
export interface SpeakerVoices {
  readonly speaker: string;
  readonly voices: readonly string[];
  readonly words_shown: number;
}

export type Lane = "Hearing" | "Who said it" | "Lines" | "Translation";

/**
 * A turn credited to a voice: from `start` to `end` seconds on the session's clock, to `voice` as Phones call it
 * then, such as "Voice 2", or None for a new voice.
 */
export interface CreditedTurn {
  readonly start: number;
  readonly end: number;
  readonly voice: string | null;
}

/**
 * What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
 * session; `label` a few words, `explanation` what happened and why, in plain words, with any score that decided it
 * beside the line it was held to; for a Hearing moment of words heard, the Live line they fed, `live_line`; and, for
 * a Who said it moment crediting a turn, the turn and its voice, `credited`; each else None.
 */
export interface Saying {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
  readonly credited: CreditedTurn | null;
}

/**
 * A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are.
 */
export interface Moment extends Saying {
  readonly at: number;
}

/**
 * A Test clip as Watching shows it: its situation and name; each of its Phones, the first Phone first; its Answer
 * key, on the first Phone's clock; its scores over its own turns, row by row; every word it was shown wrong, in the
 * order said; each line it was shown, in the order heard; who is who, each speaker in the order first said; and its
 * Intestines, each moment on the session's clock, in the order said.
 */
export interface WatchedClip {
  readonly situation: string;
  readonly name: string;
  readonly phones: readonly WatchedPhone[];
  readonly answer_key: readonly Turn[];
  readonly scores: readonly ScoredRow[];
  readonly wrong_words: readonly WrongWord[];
  readonly lines: readonly ShownLine[];
  readonly who_is_who: readonly SpeakerVoices[];
  readonly intestines: readonly Moment[];
}

/**
 * A played Hearing side as Watching shows it, with each Test clip it played, in order.
 */
export interface WatchedHearingSide extends WatchedSide {
  readonly clips: readonly WatchedClip[];
}

/**
 * A Hearing run as Watching shows it, with the Watching file of each side, played by the code before the change
 * and after it.
 */
export interface WatchedHearingRun extends WatchedRun {
  readonly route: "hearing";
  readonly before: WatchedHearingSide;
  readonly after: WatchedHearingSide;
}

/**
 * One Clause of a Translation stretch as first shown: the English heard that it came from; its Korean; when the
 * last of those words was said and when it first showed, in seconds of its stretch; and its Lag and Meaning score, as
 * its side's results keep them, rounded.
 */
export interface WatchedClause {
  readonly english: string;
  readonly korean: string;
  readonly said_s: number;
  readonly shown_s: number;
  readonly lag_s: number;
  readonly meaning_score: number;
}

/**
 * A Translation stretch as Watching shows it: its place, by the picker's value for it, and as its side's results
 * key it, its meeting, from and to, in seconds of the meeting, and its Moments' turns; each Clause first shown, in the
 * order said; and every message its reader's Phone was sent, with when, in seconds of the stretch.
 */
export interface WatchedStretch {
  readonly place: string;
  readonly meeting: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly moments: readonly number[];
  readonly clauses: readonly WatchedClause[];
  readonly received: readonly Received[];
}

/**
 * A played Translation side as Watching shows it, with each stretch it played, in order.
 */
export interface WatchedTranslationSide extends WatchedSide {
  readonly stretches: readonly WatchedStretch[];
}

/**
 * A Translation run as Watching shows it, with the Watching file of each side, played by the code before the
 * change and after it.
 */
export interface WatchedTranslationRun extends WatchedRun {
  readonly route: "translation";
  readonly before: WatchedTranslationSide;
  readonly after: WatchedTranslationSide;
}

export type Watched = WatchedHearingRun | WatchedTranslationRun;

// The Flags' limits, as Watching flags by them.
export const MEANING_STRAYED_PAST = 5;
export const SLOW_TO_APPEAR_PAST_S = 5;
