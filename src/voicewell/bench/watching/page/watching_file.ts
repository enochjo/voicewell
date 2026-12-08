// Generated from voicewell.bench.report.watching_file by `uv run python scripts/watching_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Watching file's definition (ADR 160).

import type { ToPhone } from "../../../../../phone_page/src/phone_link";

export type Language = "english" | "korean";

/**
 * A message a Phone was sent on its text connection, `message`, and `at`, in seconds on the session's clock from
 * the session's start, the moment it arrived, as the Phone looked.
 */
export interface Received {
  readonly at: number;
  readonly message: ToPhone;
}

/**
 * A Phone of a Test clip: its name; its Recording's file; where the session's moments fall in that Recording,
 * which starts at its tap, on its own clock: the session's moment `t`, in seconds, is its Recording's second
 * `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap; and every
 * message it received, as sent, with when it arrived, in seconds on the session's clock.
 */
export interface WatchedPhone {
  readonly name: string;
  readonly recording_file: string;
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
  readonly received: readonly Received[];
}

/**
 * Timed by a human transcriber, in seconds of its own meeting or clip.
 */
export interface Word {
  readonly text: string;
  readonly start_s: number;
  readonly end_s: number;
}

/**
 * In seconds of the clip.
 */
export interface AnswerLine {
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly Word[];
}

export type Lane = "Hearing" | "Who said it" | "Lines" | "Cleanup" | "Translation";

/**
 * A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are.
 */
export interface Moment {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
  readonly at: number;
}

/**
 * A Test clip as Watching shows it: its Scenario and name; each of its Phones, Phone 1 first; its Answer key, on
 * Phone 1's clock; its Measures, each said as the summary says it; and its Intestines, each moment on the session's
 * clock, in the order said.
 */
export interface WatchedClip {
  readonly scenario: string;
  readonly name: string;
  readonly phones: readonly WatchedPhone[];
  readonly answer_key: readonly AnswerLine[];
  readonly measures: readonly string[];
  readonly intestines: readonly Moment[];
}

/**
 * A Bench run as Watching shows it: when it started, as a person reads a time, its branch, its language, the name
 * of the candidate build it heard as, and each Test clip it played, in order.
 */
export interface WatchingFile {
  readonly started: string;
  readonly branch: string;
  readonly language: Language;
  readonly candidate: string;
  readonly clips: readonly WatchedClip[];
}
