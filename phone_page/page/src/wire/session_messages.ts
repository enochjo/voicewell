// Generated from voicewell.session.messages by `scripts/check write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { type SessionKey } from "./keys";
import { type Named, oneOf, type Records } from "./read";

export type FromPhone = Arrived | FromPhoneLetIn;

export interface Arrived {
  readonly kind: "arrived";
  readonly key: SessionKey;
}

export type FromPhoneLetIn = LanguageChosen | NameVoice | EndSession;

export interface LanguageChosen {
  readonly kind: "language_chosen";
  readonly language: LanguageCode;
}

export type LanguageCode = "eng_Latn" | "spa_Latn" | "zho_Hans" | "jpn_Jpan" | "kor_Hang" | "khm_Khmr" | "arb_Arab" | "rus_Cyrl" | "fra_Latn" | "ukr_Cyrl" | "por_Latn" | "ita_Latn" | "ind_Latn" | "deu_Latn" | "hin_Deva" | "ben_Beng" | "swh_Latn" | "yor_Latn";

export interface NameVoice {
  readonly kind: "name_voice";
  readonly bubble: TurnId;
  readonly name: string;
  readonly remember: boolean;
}

export type TurnId = Named<number, "TurnId">;

export interface EndSession {
  readonly kind: "end_session";
}

export interface TappedToRecord {
  readonly kind: "tapped_to_record";
  readonly audio_key: AudioKey;
  readonly rate: number;
  readonly at: number;
}

export type AudioKey = Named<string, "AudioKey">;

export type ToPhone = LetIn | Bubble | BubbleGone | SaidBy | VoiceNamed | CaughtUp | PeopleHere | LanguagesChanged | NotTranslated | VoicesNotRead | HostsCredits | SessionEnded;

export interface LetIn {
  readonly kind: "let_in";
  readonly audio_key: AudioKey;
}

export interface Bubble {
  readonly kind: "bubble";
  readonly id: TurnId;
  readonly caption: string;
  readonly heard: string | null;
  readonly progress: Progress;
}

export type Progress = "on_its_way" | "written" | "not_captioned";

export interface BubbleGone {
  readonly kind: "bubble_gone";
  readonly id: TurnId;
}

export interface SaidBy {
  readonly kind: "said_by";
  readonly voice: VoiceNumber | null;
  readonly bubbles: readonly TurnId[];
}

export type VoiceNumber = Named<number, "VoiceNumber">;

export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: VoiceNumber;
  readonly name: string;
}

export interface CaughtUp {
  readonly kind: "caught_up";
}

export interface PeopleHere {
  readonly kind: "people_here";
  readonly count: number;
}

export interface LanguagesChanged {
  readonly kind: "languages_changed";
  readonly change: LanguageChange;
  readonly language: LanguageCode;
  readonly yours: boolean;
}

export type LanguageChange = "joined" | "left" | "changed";

export interface NotTranslated {
  readonly kind: "not_translated";
}

export interface VoicesNotRead {
  readonly kind: "voices_not_read";
}

export interface HostsCredits {
  readonly kind: "hosts_credits";
  readonly low: boolean;
}

export interface SessionEnded {
  readonly kind: "session_ended";
}

const records: Records = {
  let_in: {"audio_key": "text"},
  bubble: {"id": "whole number", "caption": "text", "heard": {"orNone": "text"}, "progress": {"words": ["on_its_way", "written", "not_captioned"]}},
  bubble_gone: {"id": "whole number"},
  said_by: {"voice": {"orNone": "whole number"}, "bubbles": {"list": "whole number"}},
  voice_named: {"voice": "whole number", "name": "text"},
  caught_up: {},
  people_here: {"count": "whole number"},
  languages_changed: {"change": {"words": ["joined", "left", "changed"]}, "language": {"words": ["eng_Latn", "spa_Latn", "zho_Hans", "jpn_Jpan", "kor_Hang", "khm_Khmr", "arb_Arab", "rus_Cyrl", "fra_Latn", "ukr_Cyrl", "por_Latn", "ita_Latn", "ind_Latn", "deu_Latn", "hin_Deva", "ben_Beng", "swh_Latn", "yor_Latn"]}, "yours": "yes or no"},
  not_translated: {},
  voices_not_read: {},
  hosts_credits: {"low": "yes or no"},
  session_ended: {},
};

export const TEXT_PATH = "/phone";

export const AUDIO_PATH = "/phone/audio";

export const toPhone = oneOf<ToPhone>(records, ["let_in", "bubble", "bubble_gone", "said_by", "voice_named", "caught_up", "people_here", "languages_changed", "not_translated", "voices_not_read", "hosts_credits", "session_ended"]);

export const targetLanguages = {
  "eng_Latn": "English",
  "spa_Latn": "Español",
  "zho_Hans": "中文",
  "jpn_Jpan": "日本語",
  "kor_Hang": "한국어",
  "khm_Khmr": "ខ្មែរ",
  "arb_Arab": "العربية",
  "rus_Cyrl": "Русский",
  "fra_Latn": "Français",
  "ukr_Cyrl": "Українська",
  "por_Latn": "Português",
  "ita_Latn": "Italiano",
  "ind_Latn": "Bahasa Indonesia",
  "deu_Latn": "Deutsch",
  "hin_Deva": "हिन्दी",
  "ben_Beng": "বাংলা",
  "swh_Latn": "Kiswahili",
  "yor_Latn": "Yorùbá",
} as const;

export const readableLanguageDeviceTags = {
  "eng_Latn": "en",
  "spa_Latn": "es",
  "zho_Hans": "zh",
  "jpn_Jpan": "ja",
  "kor_Hang": "ko",
  "khm_Khmr": "km",
  "arb_Arab": "ar",
  "rus_Cyrl": "ru",
  "fra_Latn": "fr",
  "ukr_Cyrl": "uk",
} as const;
