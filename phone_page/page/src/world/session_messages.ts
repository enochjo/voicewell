// Generated from voicewell.session.phones.messages by `uv run python scripts/checks/phone_page_types.py write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { oneOf, type Records } from "./read";

/** @public */
export type FromPhone = Arrived | FromPhoneLetIn;

/** @public
 * A Phone's first message: the `key` it was given, the session's Host key or its Guests' key. Either works for as long as
 * the session runs, so a Phone whose connection dropped arrives with it again.
 */
export interface Arrived {
  readonly kind: "arrived";
  readonly key: string;
}

/** @public */
export type FromPhoneLetIn = LanguageChosen | NameVoice | EndSession;

/** @public
 * The Phone's reader chose `language`, by its code, as My language: from now on it reads in it, and the session hears it
 * spoken if it may. Until its first choice a Phone is told no Bubbles and counts as speaking nothing.
 */
export interface LanguageChosen {
  readonly kind: "language_chosen";
  readonly language: string;
}

/** @public
 * Someone at the Phone named the Voice numbered `voice`. Every Phone is then told so.
 */
export interface NameVoice {
  readonly kind: "name_voice";
  readonly voice: number;
  readonly name: string;
}

/** @public
 * The Host confirmed that the session ends for everyone. From a Guest's Phone it does nothing.
 */
export interface EndSession {
  readonly kind: "end_session";
}

/** @public */
export type FromRecorder = TappedToRecord | TimingCheckAnswered;

/** @public
 * The first message of a Recording, with the `audio_key` the Phone was told. The Phone records at `rate` samples a second,
 * and its own clock read `at`, in seconds, at the first sample. A Phone makes one Recording at a time, so this ends its
 * last. Only a Phone played by code gives it a `name`, one no other Recording has had.
 */
export interface TappedToRecord {
  readonly kind: "tapped_to_record";
  readonly audio_key: string;
  readonly rate: number;
  readonly at: number;
  readonly name: string | null;
}

/** @public
 * Answers the TimingCheck numbered `number`, at once, with what the Phone's own clock read then.
 */
export interface TimingCheckAnswered {
  readonly kind: "timing_check_answered";
  readonly number: number;
  readonly at: number;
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

/** @public */
export type ToRecorder = TimingCheck;

/** @public
 * Asks a Phone what its own clock reads, to be answered at once with the same `number`.
 */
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
