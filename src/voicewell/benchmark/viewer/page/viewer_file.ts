// Generated from voicewell.benchmark.viewer_file by `uv run python scripts/viewer_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Viewer file's definition.

import type { ToPhone } from "../../../../../phone_page/src/shown_elsewhere";

/**
 * A language of a run: its code, and its name in English, as the Viewer labels it.
 */
export interface ViewerLanguage {
  readonly code: string;
  readonly name: string;
}

/**
 * How one figure of a whole run moved, as its sides' comparison judges it: their spoken and Reading
 * languages' codes, the latter None on Diarization; its row, None on a benchmark with none; its name, such as "Latency,
 * median"; its value on each side with its unit, or none; better, worse or about the same; and its limit as said, or
 * None.
 */
export interface WholeRunMark {
  readonly spoken: string;
  readonly reading: string | null;
  readonly row: string | null;
  readonly name: string;
  readonly before: string;
  readonly after: string;
  readonly moved: "better" | "worse" | "about the same";
  readonly limit: string | null;
}

export type ErrorKind = "Deletions" | "Substitutions" | "Speaker confusion" | "Voice split" | "Haiku explained instead of translating" | "Left untranslated" | "Quality estimate over limit" | "Slow to appear";

export type ErrorStatus = "new" | "still there" | "fixed";

/**
 * One thing a run got wrong that a reader would notice: its kind; new, still there or fixed; its sides' spoken
 * and Reading languages' codes, the latter None on Diarization; its Clip or stretch, by picker value, and when on its
 * clock; what was really said, by whom on Diarization; and what each side showed in its place, an Error or not, nothing
 * for none, None for a side that played no such turn or said no such Clause.
 */
export interface ErrorFound {
  readonly kind: ErrorKind;
  readonly status: ErrorStatus;
  readonly spoken: string;
  readonly reading: string | null;
  readonly place: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly said: string;
  readonly before: string | null;
  readonly after: string | null;
}

export type SquareMoved = "worse" | "better" | "about the same" | "no limit yet" | "not played";

/**
 * One Language pair's or Condition's square in the first view's grid: its spoken and Reading languages' codes, the latter None on
 * Diarization; its name, such as "English read in Korean"; how it moved; how many of its Errors are new; and the first
 * Clip or stretch it played, by its picker value, None for a reading not played.
 */
export interface FirstSquare {
  readonly spoken: string;
  readonly reading: string | null;
  readonly name: string;
  readonly moved: SquareMoved;
  readonly new_errors: number;
  readonly place: string | null;
}

/**
 * A reading that moved, as the first view's card shows it: its languages and name, as its square has them;
 * whether it got worse or better; how many of its Errors are new; and only its headline figures that moved.
 */
export interface FirstCard {
  readonly spoken: string;
  readonly reading: string | null;
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly new_errors: number;
  readonly marks: readonly WholeRunMark[];
}

/**
 * What a run shows first, in the Viewer and at the end of scripts/bench: its one-line verdict; its grid, the codes
 * of the languages said in down the side and those read in along the top, none on Diarization, whose squares are one per
 * table, and a square for each reading; a card for each reading that moved, worse first; the names of the readings
 * about the same; and plain notes on what wasn't played or has no limit yet.
 */
export interface FirstView {
  readonly verdict: string;
  readonly said_in: readonly string[];
  readonly read_in: readonly string[];
  readonly squares: readonly FirstSquare[];
  readonly cards: readonly FirstCard[];
  readonly steady: readonly string[];
  readonly notes: readonly string[];
}

/**
 * What the Viewer shows of a run, whichever benchmark it read: the run folder's name; the run a reused before side was
 * first played in, or None; every language the run said or read, spoken ones first, in its plan's order; the codes of
 * those it said; how each figure of each Language pair or Condition moved; the run's Errors, each one's in the order they happened,
 * its Language pairs in its plan's order; and what it shows first.
 */
export interface ViewerRun {
  readonly run: string;
  readonly kept_from: string | null;
  readonly languages: readonly ViewerLanguage[];
  readonly spoken: readonly string[];
  readonly whole_run: readonly WholeRunMark[];
  readonly errors: readonly ErrorFound[];
  readonly first_view: FirstView;
}

/**
 * A played side as the Viewer shows it: the plan it read, or with none its run's name, and when the side started,
 * as an ISO time.
 */
export interface ViewerSide {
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
 * A Phone of a Clip: where the session's moments fall in its Recording, as its Recording clock says; its
 * name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds on
 * the session's clock.
 */
export interface ViewerPhone extends RecordingClock {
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

/**
 * One figure of a Metric as the Viewer shows it: its name, such as median; its value with its unit, or none; and
 * whether it is beyond its Metric's limit.
 */
export interface ShownFigure {
  readonly name: string;
  readonly value: string;
  readonly beyond: boolean;
}

/**
 * One Metric of a row: what it means, said plainly; its figures; and the limit beside them as said, or None for
 * none.
 */
export interface ScoredMetric {
  readonly name: string;
  readonly meaning: string;
  readonly figures: readonly ShownFigure[];
  readonly limit: string | null;
}

/**
 * One row of a Clip's scores: its name, its Reference turns, the
 * words said in them and how many came out wrong; its headline, the Metrics the Viewer shows first, each by its first
 * figure; and every Metric the plan shows, the headline's first. Every row holds the same Metrics in one order.
 */
export interface ScoredRow {
  readonly row: string;
  readonly turns: number;
  readonly words_said: number;
  readonly wrong_words: number;
  readonly headline: readonly ScoredMetric[];
  readonly metrics: readonly ScoredMetric[];
}

/**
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

/**
 * A Saved line a Clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
 * heard, its first word's start to its last word's end, on the first Phone's clock; its Latency, the median wait from
 * saying one of its words shown right to that word first showing, or None for none shown right; and whether that is
 * past the limit Latency is held to.
 */
export interface ShownLine {
  readonly voice: string;
  readonly words: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly latency_s: number | null;
  readonly slow: boolean;
}

/**
 * An Reference speaker of a Clip, as scoring matched them with words free to be any voice's: each
 * Voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
 * were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown.
 */
export interface SpeakerVoices {
  readonly speaker: string;
  readonly voices: readonly string[];
  readonly words_shown: number;
}

export type Lane = "Hearing" | "Who said it" | "Lines" | "Translation";

/**
 * A turn given to a voice: from `start` to `end` seconds on the session's clock, to `voice` as Phones call it
 * then, such as "Voice 2", or None for a new voice.
 */
export interface TurnGivenToVoice {
  readonly start: number;
  readonly end: number;
  readonly voice: string | null;
}

/**
 * A Bubble's language as newly told or kept: the Bubble, by its first Live line's id; its speech then, from `start`
 * to `end` seconds on the session's clock; and its language's code, or None for one no Phone speaks.
 */
export interface BubbleLanguage {
  readonly line: number;
  readonly start: number;
  readonly end: number;
  readonly language: string | null;
}

/**
 * What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
 * session; `label` a few words, `explanation` what happened and why, plainly, with any score that decided it beside
 * its line; the Live line words heard fed, `live_line`; a turn given to a voice, `given`; and a Bubble's language told,
 * `bubble_language`; each else None.
 */
export interface Saying {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
  readonly given: TurnGivenToVoice | null;
  readonly bubble_language: BubbleLanguage | null;
}

/**
 * A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are.
 */
export interface TraceEntry extends Saying {
  readonly at: number;
}

/**
 * A Clip as the Viewer shows it: its Condition and name; each of its Phones, the first Phone first; its
 * Reference, on the first Phone's clock; its scores over its own turns, row by row; every word it was shown wrong, in the
 * order said; each line it was shown, in the order heard; who is who, each speaker in the order first said; and its
 * Trace, each moment on the session's clock, in the order said.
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
}

/**
 * A played Diarization side as the Viewer shows it, with each Clip it played, in order.
 */
export interface ViewerDiarizationSide extends ViewerSide {
  readonly clips: readonly ViewerClip[];
}

/**
 * A Diarization run as the Viewer shows it, with the Viewer file of each side, played by the code before the change
 * and after it.
 */
export interface ViewerDiarizationRun extends ViewerRun {
  readonly benchmark: "diarization";
  readonly before: ViewerDiarizationSide;
  readonly after: ViewerDiarizationSide;
}

/**
 * What one reader of a Clause was shown as it first showed: the Reading language, by its code; the text; when it
 * first showed, in seconds of its stretch; and its Latency and Quality estimate, as its side's results keep them,
 * rounded.
 */
export interface ViewerReading {
  readonly language: string;
  readonly text: string;
  readonly shown_s: number;
  readonly latency_s: number;
  readonly quality_estimate: number;
}

/**
 * One Clause of a Translation stretch: the language it was said in, by its code; the words heard that it came
 * from, as said; when the last of them was said, in seconds of its stretch; and what each reader of another language
 * was shown for it, one reading per Reading language, in the run's order.
 */
export interface ViewerClause {
  readonly spoken: string;
  readonly said: string;
  readonly said_s: number;
  readonly readings: readonly ViewerReading[];
}

/**
 * A reader's Phone in a Translation stretch: the Language pair it read, by its codes, and every message it was
 * sent, with when, in seconds of the stretch.
 */
export interface ViewerReader {
  readonly spoken: string;
  readonly reading: string;
  readonly received: readonly Received[];
}

/**
 * A Translation stretch as the Viewer shows it: its place, by the picker's value for it, and as its side's results
 * key it, its meeting, from and to, in seconds of the meeting, and the utterances picked in it; each Clause, in the order said;
 * and each reader's Phone, one for each Language pair played over it.
 */
export interface ViewerStretch {
  readonly place: string;
  readonly meeting: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly utterances: readonly number[];
  readonly clauses: readonly ViewerClause[];
  readonly readers: readonly ViewerReader[];
}

/**
 * A played Translation side as the Viewer shows it, with each stretch it played, in order.
 */
export interface ViewerTranslationSide extends ViewerSide {
  readonly stretches: readonly ViewerStretch[];
}

/**
 * A Language pair a Translation run read, by its codes, and the Quality estimate past which its Clauses strayed, None
 * while it has no limit yet.
 */
export interface ViewerLanguagePair {
  readonly spoken: string;
  readonly reading: string;
  readonly quality_estimate_limit: number | null;
}

/**
 * A Translation run as the Viewer shows it, with every Language pair's Viewer files joined into one of each side, played
 * by the code before the change and after it, a Clause said alike in several readings one Clause read by each; and
 * each Language pair it read, in its plan's order.
 */
export interface ViewerTranslationRun extends ViewerRun {
  readonly benchmark: "translation";
  readonly before: ViewerTranslationSide;
  readonly after: ViewerTranslationSide;
  readonly pairs: readonly ViewerLanguagePair[];
}

export type SentToViewer = ViewerDiarizationRun | ViewerTranslationRun;

// The Errors' limits, as the Viewer marks Errors by them.
export const SLOW_TO_APPEAR_PAST_S = 5;
