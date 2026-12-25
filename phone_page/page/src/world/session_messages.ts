// Generated from voicewell.session.phones.messages by `uv run python scripts/checks/phone_page_types.py write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { oneOf, type Records } from "./read";

/** @public */
export type FromPhone = Arrived | FromPhoneLetIn;

/** @public */
export interface Arrived {
  readonly kind: "arrived";
  readonly key: string;
}

/** @public */
export type FromPhoneLetIn = LanguageChosen | NameVoice | EndSession;

/** @public */
export interface LanguageChosen {
  readonly kind: "language_chosen";
  readonly language: string;
}

/** @public */
export interface NameVoice {
  readonly kind: "name_voice";
  readonly voice: number;
  readonly name: string;
  readonly remember: boolean;
}

/** @public */
export interface EndSession {
  readonly kind: "end_session";
}

/** @public */
export type FromRecorder = TappedToRecord | TimingCheckAnswered;

/** @public */
export interface TappedToRecord {
  readonly kind: "tapped_to_record";
  readonly audio_key: string;
  readonly rate: number;
  readonly at: number;
  readonly name: string | null;
}

/** @public */
export interface TimingCheckAnswered {
  readonly kind: "timing_check_answered";
  readonly number: number;
  readonly at: number;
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
export type ToRecorder = TimingCheck;

/** @public */
export interface TimingCheck {
  readonly kind: "timing_check";
  readonly number: number;
}

// What the fields of each record read hold.
const records: Records = {
  let_in: {"audio_key": "text"},
  bubble: {"id": "whole number", "voice": {"orNone": "whole number"}, "final": {"list": "text"}, "partial": {"list": "text"}, "heard": {"list": "text"}, "speaking": "yes or no", "not_translated": "yes or no"},
  bubble_gone: {"id": "whole number"},
  corrected: {"bubbles": {"list": {"records": ["bubble"]}}, "gone": {"list": "whole number"}},
  voice_named: {"voice": "whole number", "name": "text"},
  session_languages: {"spoken": {"list": "text"}, "here": "whole number", "change": {"words": ["joined", "left", "changed"]}, "language": {"orNone": "text"}, "yours": "yes or no"},
  voices_not_read: {},
  hosts_credits: {"low": "yes or no"},
  session_ended: {},
  timing_check: {"number": "whole number"},
};

/** @public */
export const textPath = "/phone";

/** @public */
export const audioPath = "/phone/audio";

/** @public */
export const toPhone = oneOf<ToPhone>(records, ["let_in", "bubble", "bubble_gone", "corrected", "voice_named", "session_languages", "voices_not_read", "hosts_credits", "session_ended"]);

/** @public */
export const toRecorder = oneOf<ToRecorder>(records, ["timing_check"]);

/** @public */
export const targetLanguages = {
  "eng_Latn": "English",
  "spa_Latn": "Español",
  "por_Latn": "Português",
  "ita_Latn": "Italiano",
  "fra_Latn": "Français",
  "ind_Latn": "Bahasa Indonesia",
  "deu_Latn": "Deutsch",
  "arb_Arab": "العربية",
  "zho_Hans": "中文",
  "kor_Hang": "한국어",
  "jpn_Jpan": "日本語",
  "hin_Deva": "हिन्दी",
  "ben_Beng": "বাংলা",
  "swh_Latn": "Kiswahili",
  "yor_Latn": "Yorùbá",
  "khm_Khmr": "ខ្មែរ",
} as const;

/** @public */
export const targetLanguageDeviceTags = {
  "eng_Latn": "en",
  "spa_Latn": "es",
  "por_Latn": "pt",
  "ita_Latn": "it",
  "fra_Latn": "fr",
  "ind_Latn": "id",
  "deu_Latn": "de",
  "arb_Arab": "ar",
  "zho_Hans": "zh",
  "kor_Hang": "ko",
  "jpn_Jpan": "ja",
  "hin_Deva": "hi",
  "ben_Beng": "bn",
  "swh_Latn": "sw",
  "yor_Latn": "yo",
  "khm_Khmr": "km",
} as const;
