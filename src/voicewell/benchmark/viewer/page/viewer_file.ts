// Generated from voicewell.benchmark.viewer by `uv run python scripts/checks/viewer_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

/** @public
 * What the Viewer shows of a run: its folder's name and its part; the lines naming the last run, or saying there is
 * none, and its Config; its Source language, then any Target language; how each figure moved; its Errors, in order; what
 * it shows first; its worst-estimated Clauses; and the last run's Viewer file, None for none, and its own.
 */
export interface ViewerRun {
  readonly kind: "viewer_run";
  readonly run: string;
  readonly benchmark: BenchmarkPart;
  readonly compared_with: string;
  readonly config: string;
  readonly languages: readonly ViewerLanguage[];
  readonly whole_run: readonly WholeRunMark[];
  readonly errors: readonly ErrorFound[];
  readonly first_view: FirstView;
  readonly worst_estimated: readonly WorstEstimated[];
  readonly last_run: ViewerFile | null;
  readonly this_run: ViewerFile;
}

/** @public */
export type BenchmarkPart = "diarization" | "translation";

/** @public
 * A language of a run: its code, and its name in English, as the Viewer labels it.
 */
export interface ViewerLanguage {
  readonly kind: "viewer_language";
  readonly code: string;
  readonly name: string;
}

/** @public
 * How one figure of a Condition moved since the last run, as their comparison judges it: the Condition; its name, such
 * as "Latency, median"; its value in the last run, None with no last run, and in this one, with its unit, or none;
 * and better, worse or about the same.
 */
export interface WholeRunMark {
  readonly kind: "whole_run_mark";
  readonly condition: string;
  readonly name: string;
  readonly last_run: string | null;
  readonly this_run: string;
  readonly moved: Moved;
}

/** @public */
export type Moved = "better" | "worse" | "about the same";

/** @public
 * One thing a run got wrong: the kind of `error`; its status; the Target language for an Error of translation, else None;
 * its Clip and when, on its first Phone's Recording, one of translation until its translation reached the reader; what was
 * said, by whom; and what the last run and this one showed there, None for a run that played no such turn or Clause.
 */
export interface ErrorFound {
  readonly kind: "error_found";
  readonly error: ErrorKey;
  readonly status: ErrorStatus;
  readonly target: string | null;
  readonly place: string;
  readonly from_s: number;
  readonly to_s: number;
  readonly said: string;
  readonly last_run: string | null;
  readonly this_run: string | null;
}

/** @public */
export type ErrorKey = WrongBy | "voice_split" | ClauseErrorKey;

/** @public */
export type WrongBy = "deletion" | "substitution" | "speaker_confusion";

/** @public */
export type ClauseErrorKey = "explained" | "left_untranslated" | "slow";

/** @public */
export type ErrorStatus = "new" | "still there" | "fixed" | "found";

/** @public
 * What a run shows first in the Viewer: its one-line verdict; its grid, a square for each Condition; a card for
 * each Condition that moved, worse first; and the names of the Conditions about the same.
 */
export interface FirstView {
  readonly kind: "first_view";
  readonly verdict: string;
  readonly squares: readonly FirstSquare[];
  readonly cards: readonly FirstCard[];
  readonly steady: readonly string[];
}

/** @public
 * One Condition's square in the first view's grid: its name, such as "2 speakers heard by 2 phones"; how it moved, worse
 * if any of its headline Metrics got worse, else better if any got better; how many of its Errors are new; and the first
 * Clip it played, by its picker value.
 */
export interface FirstSquare {
  readonly kind: "first_square";
  readonly name: string;
  readonly moved: Moved;
  readonly new_errors: number;
  readonly place: string;
}

/** @public
 * A Condition that moved, as the first view's card shows it: its name, as its square has it; whether it got worse
 * or better; how many of its Errors are new; and only its headline figures that moved.
 */
export interface FirstCard {
  readonly kind: "first_card";
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly new_errors: number;
  readonly marks: readonly WholeRunMark[];
}

/** @public
 * A Condition's worst-estimated Clauses, as the run showed them: its name, and its Clauses, worst first.
 */
export interface WorstEstimated {
  readonly kind: "worst_estimated";
  readonly condition: string;
  readonly clauses: readonly EstimatedClause[];
}

/** @public
 * A Clause as the worst-estimated list shows it: its Clip, by picker value; when its translation first reached the
 * reader, on the session's clock, where it opens; its Final words; the form shown that was estimated worse, first or
 * final; and that form's Quality estimate, lower being better.
 */
export interface EstimatedClause {
  readonly kind: "estimated_clause";
  readonly place: string;
  readonly at: number;
  readonly said: string;
  readonly shown: string;
  readonly estimate: number;
}

/** @public
 * Each Clip a run played, in order.
 */
export interface ViewerFile {
  readonly kind: "viewer_file";
  readonly clips: readonly ViewerClip[];
}

/** @public
 * A Clip as one Condition played it: its Condition, name and Phones, the first first; its Reference, on the first Phone's
 * Recording; its words as scored, and every Metric of it; what happened inside the session; and, of the reader's Phone,
 * reading in the Target language, every message it was told, and each Clause it showed, first shown first.
 */
export interface ViewerClip {
  readonly kind: "viewer_clip";
  readonly condition: string;
  readonly name: string;
  readonly phones: readonly ViewerPhone[];
  readonly reference: readonly Turn[];
  readonly score: ClipScore;
  readonly metrics: readonly ScoredMetric[];
  readonly moments: readonly Moment[];
  readonly reader: readonly Received[];
  readonly clauses: readonly ReadClause[];
}

/** @public
 * A Phone of a Clip: where the session's moments fall in its Recording, which starts at its tap, on its own clock;
 * its name; its Recording's file on the Mac; and every message it was told, with when, in seconds on the session's
 * clock.
 */
export interface ViewerPhone {
  readonly kind: "viewer_phone";
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
  readonly name: string;
  readonly recording_file: string;
  readonly received: readonly Received[];
}

/** @public
 * What a Phone was told, `message`, and `at`, in seconds on the session's clock from its start.
 */
export interface Received {
  readonly kind: "received";
  readonly at: number;
  readonly message: ToPhone;
}

/** @public */
export type ToPhone = LetIn | Bubble | BubbleGone | Corrected | VoiceNamed | SessionLanguages | VoicesNotRead | HostsCredits | SessionEnded;

/** @public
 * The first message to a Phone let in, whose `audio_key` starts each of its Recordings.
 */
export interface LetIn {
  readonly kind: "let_in";
  readonly audio_key: string;
}

/** @public
 * The Bubble `id` as it shows from now on, in the Phone's language; only the same speech in another has its `id`. Its
 * words are `final`, then `partial`, which may still change, and `heard` those a translation is of. It has no `voice` until
 * its first Saved line. More may come while `speaking`, and it is `not_translated` when no Phone speaks its language.
 */
export interface Bubble {
  readonly kind: "bubble";
  readonly id: number;
  readonly voice: number | null;
  readonly final: readonly string[];
  readonly partial: readonly string[];
  readonly heard: readonly string[];
  readonly speaking: boolean;
  readonly not_translated: boolean;
}

/** @public
 * The Bubble `id` shows no more, as every word it showed was taken back.
 */
export interface BubbleGone {
  readonly kind: "bubble_gone";
  readonly id: number;
}

/** @public
 * Words were found to be another Voice's. Each Bubble that changed is in `bubbles` as it shows from now on, and those now
 * part of another are `gone`, by id. For a moment the Phone marks what changed.
 */
export interface Corrected {
  readonly kind: "corrected";
  readonly bubbles: readonly Bubble[];
  readonly gone: readonly number[];
}

/** @public
 * The Voice numbered `voice` has the Voice name `name` from now on, in Bubbles shown already too.
 */
export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: number;
  readonly name: string;
}

/** @public
 * The session's Source languages are `spoken`, in the order Phones offer them, and `here` Phones are in it, as one made
 * the `change`. `language` is that Phone's, None until it chooses; `yours` says it is this Phone, which by its first
 * choice has been told every Bubble so far.
 */
export interface SessionLanguages {
  readonly kind: "session_languages";
  readonly spoken: readonly string[];
  readonly here: number;
  readonly change: SessionChange;
  readonly language: string | null;
  readonly yours: boolean;
}

/** @public */
export type SessionChange = "joined" | "left" | "changed";

/** @public
 * Tells a Host's Phone that its Group's Enrolled voices couldn't be read, so no one will be recognised or remembered.
 */
export interface VoicesNotRead {
  readonly kind: "voices_not_read";
}

/** @public
 * Tells a Host's Phone, as it is let in and at each change, whether its Credits are `low`, so the session soon ends.
 */
export interface HostsCredits {
  readonly kind: "hosts_credits";
  readonly low: boolean;
}

/** @public
 * The session has ended for everyone, and nothing more is told of it.
 */
export interface SessionEnded {
  readonly kind: "session_ended";
}

/** @public
 * One turn of a Reference, in seconds from the start of what it was said in, by `speaker`, in their `language`, such as
 * "eng_Latn".
 */
export interface Turn {
  readonly kind: "turn";
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly Word[];
  readonly language: string;
}

/** @public
 * A word timed by a human transcriber, in seconds from the start of what it was said in.
 */
export interface Word {
  readonly kind: "word";
  readonly text: string;
  readonly start_s: number;
  readonly end_s: number;
}

/** @public
 * One Clip scored whole: its words said, and the wrong words tcpWER counts. Its said words shown wrong, in the order said, as
 * tcpWER counts them, unless right with words free to be any Voice's, so shown as another person's; its Saved lines, in the
 * order heard; who is who; and its words shown that nobody said, with words free to be any Voice's.
 */
export interface ClipScore {
  readonly kind: "clip_score";
  readonly words_said: number;
  readonly wrong_words: number;
  readonly said_wrong: readonly WrongWord[];
  readonly lines: readonly ShownLine[];
  readonly who_is_who: readonly SpeakerVoices[];
  readonly words_inserted: number;
}

/** @public
 * A word said that a Clip's reader was shown wrong, `by` how: its Reference turn, counted from 0; the word as said, cleaned
 * up as scored, and when, on the first Phone's Recording; and what was shown in its place and under which Voice, by its
 * number, nothing and None for a deletion.
 */
export interface WrongWord {
  readonly kind: "wrong_word";
  readonly by: WrongBy;
  readonly turn: number;
  readonly said: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly shown: string;
  readonly voice: number | null;
}

/** @public
 * A Saved line: its Voice's number and its words; when they were heard, on the first Phone's Recording; and how long after it
 * was said a word of it shown right first showed on any Phone, at the median, in seconds, None with no word shown right.
 */
export interface ShownLine {
  readonly kind: "shown_line";
  readonly voice: number;
  readonly words: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly appeared_after_s: number | null;
}

/** @public
 * A Speaker of a Clip, as scoring matched them with words free to be any Voice's: the number of each Voice most of whose
 * words shown right they said, the one showing most of theirs first; and how many of their words were shown right, under
 * any Voice. Two or more Voices are one person split; no Voice and no word, never shown.
 */
export interface SpeakerVoices {
  readonly kind: "speaker_voices";
  readonly speaker: string;
  readonly voices: readonly number[];
  readonly words_shown: number;
}

/** @public
 * One Metric of a Clip as the Viewer shows it: what it means, said plainly; and its figures.
 */
export interface ScoredMetric {
  readonly kind: "scored_metric";
  readonly name: string;
  readonly meaning: string;
  readonly figures: readonly ShownFigure[];
}

/** @public
 * One figure of a Metric as the Viewer shows it: its name, such as median; and its value with its unit, or none.
 */
export interface ShownFigure {
  readonly kind: "shown_figure";
  readonly name: string;
  readonly value: string;
}

/** @public
 * One thing that happened inside a session: when, in seconds on its clock; the lane it is of, and its Phone, by name, None
 * for the whole session; said in a few words, its `label`, and in full; and what the timeline draws of it, if anything.
 */
export interface Moment {
  readonly kind: "moment";
  readonly at: number;
  readonly lane: Lane;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  readonly drawn: LineGrown | TurnGiven | SpeakerDrifted | SpotWeighed | null;
}

/** @public */
export type Lane = "Hearing" | "Who said it" | "Lines" | "Translation";

/** @public
 * The line `line`, by its id, was heard so far, a moment's label being all it then read.
 */
export interface LineGrown {
  readonly kind: "line_grown";
  readonly line: number;
}

/** @public
 * A Local speaker's turn so far was given to its `voice`; given again once the Local speaker moves.
 */
export interface TurnGiven {
  readonly kind: "turn_given";
  readonly phone: string;
  readonly speaker: number;
  readonly start: number;
  readonly end: number;
  readonly voice: VoiceThen;
}

/** @public
 * What a voice was called at that moment, which can't be worked out later: its `number`, None before a word is kept for it,
 * so while no Phone shows it; its place in the order voices were `made`, from 1; and its Voice name, or None.
 */
export interface VoiceThen {
  readonly kind: "voice_then";
  readonly number: number | null;
  readonly made: number;
  readonly name: string | null;
}

/** @public
 * A Local speaker's speech from `start` to `end` sounds more like the voice `sounds_like`, with `chance`, or like no known
 * one if None, than like its own speech before it, with the chance `its_own`. Only told: nothing is split or moved.
 */
export interface SpeakerDrifted {
  readonly kind: "speaker_drifted";
  readonly phone: string;
  readonly speaker: number;
  readonly start: number;
  readonly end: number;
  readonly sounds_like: VoiceThen | null;
  readonly chance: number;
  readonly its_own: number;
}

/** @public
 * The word scorer made a spot final, from `start` to `end`: its candidates, likeliest first, the first being shown, their
 * chances adding up to 1. `phone` heard what is shown, or for nothing, was surest of what it heard.
 */
export interface SpotWeighed {
  readonly kind: "spot_weighed";
  readonly phone: string;
  readonly start: number;
  readonly end: number;
  readonly candidates: readonly CandidateWeighed[];
}

/** @public
 * One answer to what was said at a spot: a `word`, or None for nothing; and the chance the word scorer gave it.
 */
export interface CandidateWeighed {
  readonly kind: "candidate_weighed";
  readonly word: string | null;
  readonly chance: number;
}

/** @public
 * A Clause the reader was shown in its Target language: the Final words it translates; its translation as it
 * first showed and as it showed last; when its words were said, from the first's start to the last's end, on the
 * first Phone's Recording; when its translation first reached the reader, on the session's clock; its Latency, in
 * seconds; and the Quality estimate of each form, first and final, None where not estimated.
 */
export interface ReadClause {
  readonly kind: "read_clause";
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

/** @public */
export const errorKinds = {
  "deletion": {
    "name": "Deletions",
    "word": {
      "told": "deleted",
      "style": {
        "textDecoration": "line-through",
        "color": "#b33",
        "opacity": 0.8,
      },
    },
  },
  "substitution": {
    "name": "Substitutions",
    "word": {
      "told": "shown as \"{shown}\"",
      "style": {
        "background": "#d93b3b",
        "color": "#fff",
        "borderRadius": 3,
        "padding": "0 2px",
      },
    },
  },
  "speaker_confusion": {
    "name": "Speaker confusion",
    "word": {
      "told": "shown as {voice}'s",
      "style": {
        "background": "#f6d77a",
        "borderRadius": 3,
        "padding": "0 2px",
      },
    },
  },
  "voice_split": {
    "name": "Voice split",
    "word": null,
  },
  "explained": {
    "name": "Haiku explained instead of translating",
    "word": null,
  },
  "left_untranslated": {
    "name": "Left untranslated",
    "word": null,
  },
  "slow": {
    "name": "Slow to appear",
    "word": null,
  },
} as const;
