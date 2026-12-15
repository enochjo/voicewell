// Generated from voicewell.bench.watching_file by `uv run python scripts/watching_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from the Watching file's definition.

import type { ToPhone } from "../../../../../phone_page/src/shown_elsewhere";

/**
 * A language of a run: its code, and its name in English, as Watching labels it.
 */
export interface WatchedLanguage {
  readonly code: string;
  readonly name: string;
}

/**
 * How one figure of a whole run moved, as its reading's comparison judges it: its reading's spoken and Reading
 * languages' codes, the latter None on Hearing; its row, None on a route with none; its name, such as "First shown,
 * typical"; its value on each side with its unit, or none; better, worse or about the same; and its limit as said, or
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

export type FlagKind = "Missed words" | "Misheard" | "Wrong person" | "Voice split" | "Wrong language" | "Haiku explained instead of translating" | "Left untranslated" | "Meaning strayed" | "Slow to appear";

export type FlagStatus = "new" | "still there" | "fixed";

/**
 * One thing a run got wrong that a reader would notice: its kind; new, still there or fixed; its reading's spoken
 * and Reading languages' codes, the latter None on Hearing; its Test clip or stretch, by picker value, and when on its
 * clock; what was really said, by whom on Hearing; and what each side showed in its place, flagged or not, nothing for
 * none, None for a side that played no such turn or said no such Clause.
 */
export interface Flag {
  readonly kind: FlagKind;
  readonly status: FlagStatus;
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
 * One reading's square in the first view's grid: its spoken and Reading languages' codes, the latter None on
 * Hearing; its name, such as "English read in Korean"; how it moved; how many of its Flags are new; and the first
 * Test clip or stretch it played, by its picker value, None for a reading not played.
 */
export interface FirstSquare {
  readonly spoken: string;
  readonly reading: string | null;
  readonly name: string;
  readonly moved: SquareMoved;
  readonly new_flags: number;
  readonly place: string | null;
}

/**
 * A reading that moved, as the first view's card shows it: its languages and name, as its square has them;
 * whether it got worse or better; how many of its Flags are new; and only its headline figures that moved.
 */
export interface FirstCard {
  readonly spoken: string;
  readonly reading: string | null;
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly new_flags: number;
  readonly marks: readonly WholeRunMark[];
}

/**
 * What a run shows first, in Watching and at the end of scripts/bench: its one-line verdict; its grid, the codes
 * of the languages said in down the side and those read in along the top, none on Hearing, whose squares are one per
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
 * What Watching shows of a run, whichever route it read: the run folder's name; the run a reused before side was
 * first played in, or None; every language the run said or read, spoken ones first, in its plan's order; the codes of
 * those it said; how each figure of each reading moved; the run's Flags, each reading's in the order they happened,
 * its readings in its plan's order; and what it shows first.
 */
export interface WatchedRun {
  readonly run: string;
  readonly kept_from: string | null;
  readonly languages: readonly WatchedLanguage[];
  readonly spoken: readonly string[];
  readonly whole_run: readonly WholeRunMark[];
  readonly flags: readonly Flag[];
  readonly first_view: FirstView;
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
 * its line; the Live line words heard fed, `live_line`; a turn credited, `credited`; and a Bubble's language told,
 * `bubble_language`; each else None.
 */
export interface Saying {
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly live_line: number | null;
  readonly credited: CreditedTurn | null;
  readonly bubble_language: BubbleLanguage | null;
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
 * What one reader of a Clause was shown as it first showed: the Reading language, by its code; the text; when it
 * first showed, in seconds of its stretch; and its Lag and Meaning score, as its side's results keep them, rounded.
 */
export interface WatchedReading {
  readonly language: string;
  readonly text: string;
  readonly shown_s: number;
  readonly lag_s: number;
  readonly meaning_score: number;
}

/**
 * One Clause of a Translation stretch: the language it was said in, by its code; the words heard that it came
 * from, as said; when the last of them was said, in seconds of its stretch; and what each reader of another language
 * was shown for it, one reading per Reading language, in the run's order.
 */
export interface WatchedClause {
  readonly spoken: string;
  readonly said: string;
  readonly said_s: number;
  readonly readings: readonly WatchedReading[];
}

/**
 * A reader's Phone in a Translation stretch: the Language pair it read, by its codes, and every message it was
 * sent, with when, in seconds of the stretch.
 */
export interface WatchedReader {
  readonly spoken: string;
  readonly reading: string;
  readonly received: readonly Received[];
}

/**
 * A Translation stretch as Watching shows it: its place, by the picker's value for it, and as its side's results
 * key it, its meeting, from and to, in seconds of the meeting, and its Moments' turns; each Clause, in the order said;
 * and each reader's Phone, one for each Language pair played over it.
 */
export interface WatchedStretch {
  readonly place: string;
  readonly meeting: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly moments: readonly number[];
  readonly clauses: readonly WatchedClause[];
  readonly readers: readonly WatchedReader[];
}

/**
 * A played Translation side as Watching shows it, with each stretch it played, in order.
 */
export interface WatchedTranslationSide extends WatchedSide {
  readonly stretches: readonly WatchedStretch[];
}

/**
 * A Language pair a Translation run read, by its codes, and the Meaning score past which its Clauses strayed, None
 * while it has no limit yet.
 */
export interface WatchedPair {
  readonly spoken: string;
  readonly reading: string;
  readonly meaning_strayed_past: number | null;
}

/**
 * A Translation run as Watching shows it, with every reading's Watching files joined into one of each side, played
 * by the code before the change and after it, a Clause said alike in several readings one Clause read by each; and
 * each Language pair it read, in its plan's order.
 */
export interface WatchedTranslationRun extends WatchedRun {
  readonly route: "translation";
  readonly before: WatchedTranslationSide;
  readonly after: WatchedTranslationSide;
  readonly pairs: readonly WatchedPair[];
}

export type Watched = WatchedHearingRun | WatchedTranslationRun;

// The Flags' limits, as Watching flags by them.
export const SLOW_TO_APPEAR_PAST_S = 5;
