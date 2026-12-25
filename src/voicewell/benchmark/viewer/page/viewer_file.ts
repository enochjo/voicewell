// Generated from voicewell.benchmark.viewer by `uv run python scripts/checks/viewer_file_types.py write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

/** @public */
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

/** @public */
export interface ViewerLanguage {
  readonly kind: "viewer_language";
  readonly code: string;
  readonly name: string;
}

/** @public */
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

/** @public */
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

/** @public */
export interface FirstView {
  readonly kind: "first_view";
  readonly verdict: string;
  readonly squares: readonly FirstSquare[];
  readonly cards: readonly FirstCard[];
  readonly steady: readonly string[];
}

/** @public */
export interface FirstSquare {
  readonly kind: "first_square";
  readonly name: string;
  readonly moved: Moved;
  readonly new_errors: number;
  readonly place: string;
}

/** @public */
export interface FirstCard {
  readonly kind: "first_card";
  readonly name: string;
  readonly moved: "worse" | "better";
  readonly new_errors: number;
  readonly marks: readonly WholeRunMark[];
}

/** @public */
export interface WorstEstimated {
  readonly kind: "worst_estimated";
  readonly condition: string;
  readonly clauses: readonly EstimatedClause[];
}

/** @public */
export interface EstimatedClause {
  readonly kind: "estimated_clause";
  readonly place: string;
  readonly at: number;
  readonly said: string;
  readonly shown: string;
  readonly estimate: number;
}

/** @public */
export interface ViewerFile {
  readonly kind: "viewer_file";
  readonly clips: readonly ViewerClip[];
}

/** @public */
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

/** @public */
export interface ViewerPhone {
  readonly kind: "viewer_phone";
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
  readonly name: string;
  readonly recording_file: string;
  readonly received: readonly Received[];
}

/** @public */
export interface Received {
  readonly kind: "received";
  readonly at: number;
  readonly message: ToPhone;
}

/** @public */
export type ToPhone = LetIn | Bubble | BubbleGone | Corrected | VoiceNamed | SessionLanguages | VoicesNotRead | HostsCredits | SessionEnded;

/** @public */
export interface LetIn {
  readonly kind: "let_in";
  readonly audio_key: string;
}

/** @public */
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

/** @public */
export interface BubbleGone {
  readonly kind: "bubble_gone";
  readonly id: number;
}

/** @public */
export interface Corrected {
  readonly kind: "corrected";
  readonly bubbles: readonly Bubble[];
  readonly gone: readonly number[];
}

/** @public */
export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: number;
  readonly name: string;
}

/** @public */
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

/** @public */
export interface VoicesNotRead {
  readonly kind: "voices_not_read";
}

/** @public */
export interface HostsCredits {
  readonly kind: "hosts_credits";
  readonly low: boolean;
}

/** @public */
export interface SessionEnded {
  readonly kind: "session_ended";
}

/** @public */
export interface Turn {
  readonly kind: "turn";
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly Word[];
  readonly language: string;
}

/** @public */
export interface Word {
  readonly kind: "word";
  readonly text: string;
  readonly start_s: number;
  readonly end_s: number;
}

/** @public */
export interface ClipScore {
  readonly kind: "clip_score";
  readonly words_said: number;
  readonly wrong_words: number;
  readonly said_wrong: readonly WrongWord[];
  readonly lines: readonly ShownLine[];
  readonly who_is_who: readonly SpeakerVoices[];
  readonly words_inserted: number;
}

/** @public */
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

/** @public */
export interface ShownLine {
  readonly kind: "shown_line";
  readonly voice: number;
  readonly words: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly appeared_after_s: number | null;
}

/** @public */
export interface SpeakerVoices {
  readonly kind: "speaker_voices";
  readonly speaker: string;
  readonly voices: readonly number[];
  readonly words_shown: number;
}

/** @public */
export interface ScoredMetric {
  readonly kind: "scored_metric";
  readonly name: string;
  readonly meaning: string;
  readonly figures: readonly ShownFigure[];
}

/** @public */
export interface ShownFigure {
  readonly kind: "shown_figure";
  readonly name: string;
  readonly value: string;
}

/** @public */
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

/** @public */
export interface LineGrown {
  readonly kind: "line_grown";
  readonly line: number;
}

/** @public */
export interface TurnGiven {
  readonly kind: "turn_given";
  readonly phone: string;
  readonly speaker: number;
  readonly start: number;
  readonly end: number;
  readonly voice: VoiceThen;
}

/** @public */
export interface VoiceThen {
  readonly kind: "voice_then";
  readonly number: number | null;
  readonly made: number;
  readonly name: string | null;
}

/** @public */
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

/** @public */
export interface SpotWeighed {
  readonly kind: "spot_weighed";
  readonly phone: string;
  readonly start: number;
  readonly end: number;
  readonly candidates: readonly CandidateWeighed[];
}

/** @public */
export interface CandidateWeighed {
  readonly kind: "candidate_weighed";
  readonly word: string | null;
  readonly chance: number;
}

/** @public */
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
