// Generated from voicewell.bench.hearing.watching.watching_file by `uv run python scripts/watching_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Watching file's definition.

import type { ToPhone } from "../../../../../../phone_page/src/phone_link";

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

export type Lane = "Hearing" | "Who said it" | "Lines" | "Cleanup" | "Translation";

/**
 * What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
 * session; `label` a few words, `explanation` what happened and why, in plain words, with any score that decided it
 * beside the line it was held to; and, for a Hearing moment of words heard, the Live line they fed, `live_line`, else
 * None.
 */
export interface Saying {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
}

/**
 * A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are.
 */
export interface Moment extends Saying {
  readonly at: number;
}

/**
 * A Test clip as Watching shows it: its situation and name; each of its Phones, the first Phone first; its Answer
 * key, on the first Phone's clock; its scores over its own turns, row by row; and its Intestines, each moment on the
 * session's clock, in the order said.
 */
export interface WatchedClip {
  readonly situation: string;
  readonly name: string;
  readonly phones: readonly WatchedPhone[];
  readonly answer_key: readonly Turn[];
  readonly scores: readonly ScoredRow[];
  readonly intestines: readonly Moment[];
}

/**
 * A played side as Watching shows it: the plan it read, when the side started, as an ISO time, and each Test clip
 * it played, in order.
 */
export interface WatchingFile {
  readonly plan: string;
  readonly started: string;
  readonly clips: readonly WatchedClip[];
}

export type Side = "before" | "after";

/**
 * What Watching shows: a Watching file, with the run folder it is kept in, which side of that run it is, and the
 * run a reused before side was first played in, or None.
 */
export interface Watched extends WatchingFile {
  readonly run: string;
  readonly side: Side;
  readonly kept_from: string | null;
}
