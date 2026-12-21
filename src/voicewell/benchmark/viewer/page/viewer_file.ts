// Generated from voicewell.benchmark.viewer.file by `uv run python scripts/viewer_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Viewer file's definition.

import type { ToPhone } from "../../../../../phone_page/page/src/shown_elsewhere";

/** @public */
export type BenchmarkPart = "diarization" | "translation";

/** @public
 * A language of a run: its code, and its name in English, as the Viewer labels it.
 */
export interface ViewerLanguage {
  readonly code: string;
  readonly name: string;
}

/** @public */
export type Moved = "better" | "worse" | "about the same";

/** @public
 * How one figure of a whole run moved since the last run, as their comparison judges it: the Source language's
 * code, and the Target language's for a figure of translation, else None; its row, None for none; its name, such as
 * "Latency, median"; its value in the last run, None with no last run, and in this one, with its unit, or none;
 * and better, worse or about the same.
 */
export interface WholeRunMark {
  readonly source: string;
  readonly target: string | null;
  readonly row: string | null;
  readonly name: string;
  readonly last_run: string | null;
  readonly this_run: string;
  readonly moved: Moved;
}

/** @public */
export type ErrorKind = "Deletions" | "Substitutions" | "Speaker confusion" | "Voice split" | "Haiku explained instead of translating" | "Left untranslated" | "Slow to appear";

/** @public */
export type ErrorStatus = "new" | "still there" | "fixed" | "found";

/** @public
 * One thing a run got wrong that a reader would notice: its kind; its status; the Source language, and the Target
 * language for an Error of translation, else None; its Clip and when, on its first Phone's clock, one of translation
 * until its translation reached the reader; what was said, by whom; and what the last run and this one showed
 * there, None for a run that played no such turn or Clause, or no last run.
 */
export interface ErrorFound {
  readonly kind: ErrorKind;
  readonly status: ErrorStatus;
  readonly source: string;
  readonly target: string | null;
  readonly place: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly said: string;
  readonly last_run: string | null;
  readonly this_run: string | null;
}

/** @public */
export type SquareMoved = "worse" | "better" | "about the same";

/** @public
 * One Condition's square in the first view's grid, or the run's when it kept no Condition: its name, such as "2
 * speakers heard by 2 phones"; how it moved; how many of its Errors are new; and the first Clip it played, by its
 * picker value.
 */
export interface FirstSquare {
  readonly name: string;
  readonly moved: SquareMoved;
  readonly new_errors: number;
  readonly place: string;
}

/** @public
 * A Condition that moved, as the first view's card shows it: its name, as its square has it; whether it got worse
 * or better; how many of its Errors are new; and only its headline figures that moved.
 */
export interface FirstCard {
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly new_errors: number;
  readonly marks: readonly WholeRunMark[];
}

/** @public
 * What a run shows first in the Viewer: its one-line verdict; its grid, a square for each Condition; a card for
 * each Condition that moved, worse first; and the names of the Conditions about the same.
 */
export interface FirstView {
  readonly verdict: string;
  readonly squares: readonly FirstSquare[];
  readonly cards: readonly FirstCard[];
  readonly steady: readonly string[];
}

/** @public
 * A Clause as the worst-estimated list shows it: its Clip, by picker value; when its translation first reached the
 * reader, on the session's clock, where it opens; its Final words; the form shown that was estimated worse, first or
 * final; and that form's Quality estimate, lower being better.
 */
export interface EstimatedClause {
  readonly place: string;
  readonly at: number;
  readonly said: string;
  readonly shown: string;
  readonly estimate: number;
}

/** @public
 * A Condition's worst-estimated Clauses, as the run showed them: its name, and its Clauses, worst first.
 */
export interface WorstEstimated {
  readonly condition: string;
  readonly clauses: readonly EstimatedClause[];
}

/** @public
 * Where the session's moments fall in a Phone's Recording, which starts at its tap, on its own clock: the
 * session's moment `t`, in seconds, is its Recording's second
 * `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap.
 */
export interface RecordingClock {
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
}

/** @public
 * A message a Phone was sent on its text connection, `message`, and `at`, in seconds on the session's clock from
 * the session's start, the moment it arrived, as the Phone looked.
 */
export interface Received {
  readonly at: number;
  readonly message: ToPhone;
}

/** @public
 * A Phone of a Clip: where the session's moments fall in its Recording, as its Recording clock says; its
 * name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds on
 * the session's clock.
 */
export interface ViewerPhone extends RecordingClock {
  readonly name: string;
  readonly recording_file: string;
  readonly received: readonly Received[];
}

/** @public
 * Timed by a human transcriber, in seconds from the start of what it was said in.
 */
export interface Word {
  readonly text: string;
  readonly start_s: number;
  readonly end_s: number;
}

/** @public
 * One turn, in seconds from the start of what it was said in, by `speaker`, in their language `language`, a
 * language code such as "eng_Latn".
 */
export interface Turn {
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly Word[];
  readonly language: string;
}

/** @public
 * One figure of a Metric as the Viewer shows it: its name, such as median; and its value with its unit, or none.
 */
export interface ShownFigure {
  readonly name: string;
  readonly value: string;
}

/** @public
 * One Metric of a row: what it means, said plainly; and its figures.
 */
export interface ScoredMetric {
  readonly name: string;
  readonly meaning: string;
  readonly figures: readonly ShownFigure[];
}

/** @public
 * One row of a Clip's scores: its name, its Reference turns, the
 * words said in them and how many came out wrong; and every Metric. Every row holds the same Metrics in one order.
 */
export interface ScoredRow {
  readonly row: string;
  readonly turns: number;
  readonly words_said: number;
  readonly wrong_words: number;
  readonly metrics: readonly ScoredMetric[];
}

/** @public
 * A word said that a Clip's reader was shown wrong, as scoring found it: a deletion, a substitution by another, or
 * shown right under another Speaker's Voice, a speaker confusion; its Reference turn, counted from 0; the word as
 * said, cleaned up as scored, and when, on the first Phone's clock; and what was shown in its place and under which
 * voice, nothing and None for a deletion.
 */
export interface WrongWord {
  readonly kind: "deletion" | "substitution" | "speaker confusion";
  readonly turn: number;
  readonly said: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly shown: string;
  readonly voice: string | null;
}

/** @public
 * A Saved line a Clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
 * heard, its first word's start to its last word's end, on the first Phone's clock; and its Latency, the median wait
 * from saying one of its words shown right to that word first showing, or None for none shown right.
 */
export interface ShownLine {
  readonly voice: string;
  readonly words: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly latency_s: number | null;
}

/** @public
 * An Reference speaker of a Clip, as scoring matched them with words free to be any voice's: each
 * Voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
 * were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown.
 */
export interface SpeakerVoices {
  readonly speaker: string;
  readonly voices: readonly string[];
  readonly words_shown: number;
}

/** @public */
export type Lane = "Hearing" | "Who said it" | "Lines" | "Translation";

/** @public
 * A turn given to a voice: from `start` to `end` seconds on the session's clock, to `voice` as Phones call it
 * then, such as "Voice 2", or None for a new voice.
 */
export interface TurnGivenToVoice {
  readonly start: number;
  readonly end: number;
  readonly voice: string | null;
}

/** @public
 * A Bubble's language as newly told or kept: the Bubble, by its first Live line's id; its speech then, from `start`
 * to `end` seconds on the session's clock; and its language's code, or None for one no Phone speaks.
 */
export interface BubbleLanguage {
  readonly line: number;
  readonly start: number;
  readonly end: number;
  readonly language: string | null;
}

/** @public
 * A Local speaker's recent speech, from `start` to `end` seconds on the session's clock, sounding more like
 * `sounds_like`, a Voice as Phones call it then, such as "Voice 2", or like no known Voice if None, than its own
 * pooled voice. Only watched: nothing is split and no Voice changes.
 */
export interface DriftFlag {
  readonly start: number;
  readonly end: number;
  readonly sounds_like: string | null;
}

/** @public
 * One candidate for what was said at a spot: its word, None for nothing said here; and the word scorer's chance it
 * is what was said.
 */
export interface CandidateWeighed {
  readonly word: string | null;
  readonly chance: number;
}

/** @public
 * A spot made final, from `start` to `end` seconds on the session's clock: every candidate for what was said there,
 * likeliest first, their chances adding up to 1. The first is the one shown.
 */
export interface SpotWeighed {
  readonly start: number;
  readonly end: number;
  readonly candidates: readonly CandidateWeighed[];
}

/** @public
 * What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
 * session; `label` a few words, `explanation` what happened and why, plainly, with any score that decided it beside
 * its line; the Live line words heard fed, `live_line`; a turn given to a voice, `given`; a Bubble's language told,
 * `bubble_language`; a Local speaker's drift flagged, `drift`; a spot made final, `weighed`; each else None.
 */
export interface Saying {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
  readonly given: TurnGivenToVoice | null;
  readonly bubble_language: BubbleLanguage | null;
  readonly drift: DriftFlag | null;
  readonly weighed: SpotWeighed | null;
}

/** @public
 * A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are.
 */
export interface TraceEntry extends Saying {
  readonly at: number;
}

/** @public
 * A Clause the reader was shown in its Target language: the Final words it translates; its translation as it
 * first showed and as it showed last; when its words were said, from the first's start to the last's end, on the
 * first Phone's clock; when its translation first reached the reader, on the session's clock; its Latency, in
 * seconds; and the Quality estimate of each form, first and final, None where not estimated.
 */
export interface ViewerClause {
  readonly said: string;
  readonly first: string;
  readonly final: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly shown_at: number;
  readonly latency_s: number;
  readonly first_estimate: number | null;
  readonly final_estimate: number | null;
}

/** @public
 * A Clip as the Viewer shows it: its Condition, name and Phones, the first first; its Reference, on the first Phone's
 * clock; its scores, row by row; every word shown wrong, line shown and Speaker's Voices, in order; its Trace and every
 * message the reader Phone, reading in the Target language, received, on the session's clock; and each Clause the
 * reader was shown, first shown first.
 */
export interface ViewerClip {
  readonly condition: string;
  readonly name: string;
  readonly phones: readonly ViewerPhone[];
  readonly reference: readonly Turn[];
  readonly scores: readonly ScoredRow[];
  readonly wrong_words: readonly WrongWord[];
  readonly lines: readonly ShownLine[];
  readonly who_is_who: readonly SpeakerVoices[];
  readonly trace: readonly TraceEntry[];
  readonly reader: readonly Received[];
  readonly clauses: readonly ViewerClause[];
}

/** @public
 * A run's Viewer file: when the run started, as an ISO time, and each Clip it played, in order.
 */
export interface ViewerFile {
  readonly started: string;
  readonly clips: readonly ViewerClip[];
}

/** @public
 * What the Viewer shows of a run: its folder's name, part and Translation direction, None for none; the line naming
 * the last run, or saying there is none; the line naming the Config it played; its languages, the Source language first, and those said; how each figure
 * moved; its Errors, in order; what it shows first; each Condition's worst-estimated Clauses; and the Viewer file of
 * the last run, None for none, and its own.
 */
export interface ViewerRun {
  readonly run: string;
  readonly benchmark: BenchmarkPart;
  readonly direction: string | null;
  readonly compared_with: string;
  readonly config: string;
  readonly languages: readonly ViewerLanguage[];
  readonly source_languages: readonly string[];
  readonly whole_run: readonly WholeRunMark[];
  readonly errors: readonly ErrorFound[];
  readonly first_view: FirstView;
  readonly worst_estimated: readonly WorstEstimated[];
  readonly last_run: ViewerFile | null;
  readonly this_run: ViewerFile;
}

/** @public */
export type SentToViewer = ViewerRun;
