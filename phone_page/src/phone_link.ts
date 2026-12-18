// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates.

/**
 * One word of a line or a Bubble as a Phone shows it. Its `kind` is "heard"; "drowned", a word said there that
 * no Phone heard clearly, shown in grey; or "guessed", a guess at a Drowned word, shown marked as a guess.
 */
export interface ShownWord {
  readonly text: string;
  readonly kind: "heard" | "drowned" | "guessed";
}

// Whether `word`, JSON as read, is a ShownWord: an object with exactly its text and one of its kinds.
function isShownWord(word: unknown): boolean {
  return (
    typeof word === "object" &&
    word !== null &&
    Object.keys(word).length === 2 &&
    "text" in word &&
    typeof word.text === "string" &&
    "kind" in word &&
    (word.kind === "heard" || word.kind === "drowned" || word.kind === "guessed")
  );
}

/** The type of a field of a message or an answer besides its kind, as the Phone link reads it. */
export type FieldType = "shown words" | "string" | "string or none" | "session change" | "number" | "whole number" | "yes or no" | "strings" | "whole numbers";

// Whether `field`, JSON as read, is of each FieldType.
const holds: { readonly [Type in FieldType]: (field: unknown) => boolean } = {
  "shown words": (field) => Array.isArray(field) && field.every(isShownWord),
  "string": (field) => typeof field === "string",
  "string or none": (field) => field === null || typeof field === "string",
  "session change": (field) => field === "joined" || field === "left" || field === "changed",
  "number": (field) => typeof field === "number",
  "whole number": (field) => Number.isInteger(field),
  "yes or no": (field) => typeof field === "boolean",
  "strings": (field) => Array.isArray(field) && field.every((one) => typeof one === "string"),
  "whole numbers": (field) => Array.isArray(field) && field.every(Number.isInteger),
};

// `text`, as received, as the named shape its kind gives, when it is JSON of an object with exactly that kind's
// `fields`, each of its FieldType.
function readNamed<Named extends { readonly kind: string }>(
  text: string,
  fields: { readonly [Kind in Named["kind"]]: Readonly<Record<string, FieldType>> },
): Named | undefined {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return undefined;
  }
  if (
    typeof value !== "object" ||
    value === null ||
    !("kind" in value) ||
    typeof value.kind !== "string" ||
    !Object.hasOwn(fields, value.kind)
  ) {
    return undefined;
  }
  const expected: Readonly<Record<string, FieldType>> = fields[value.kind as Named["kind"]];
  const arrived = Object.entries(value).filter(([name]) => name !== "kind");
  const matches =
    arrived.length === Object.keys(expected).length &&
    arrived.every(([name, field]) => {
      const type = Object.hasOwn(expected, name) ? expected[name] : undefined;
      return type !== undefined && holds[type](field);
    });
  return matches ? (value as Named) : undefined;
}

/**
 * Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
 * other Phone that arrives with it in as a Guest's Phone while the session runs, and the path under the Session
 * address where this Phone alone opens its audio connection.
 */
export interface HostsPhone {
  readonly kind: "hosts_phone";
  readonly invite: string;
  readonly audio_path: string;
}

/**
 * Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
 * where this Phone alone opens its audio connection.
 */
export interface GuestsPhone {
  readonly kind: "guests_phone";
  readonly audio_path: string;
}

/**
 * Sends a Phone one Saved line to show: its `id`, unique in the session; the Voice credited with it,
 * numbered from 1; its `words`, in the order said; `said_at`, its first word's start in seconds from the session's
 * start; and the Live line it replaces. A line sent again with the same id replaces the one shown.
 */
export interface LineSaved {
  readonly kind: "line_saved";
  readonly id: number;
  readonly voice: number;
  readonly words: readonly ShownWord[];
  readonly said_at: number;
  readonly live_line: number;
}

/**
 * Sends a Phone one Live line to show, as it is now: its `id`, unique in the session; its words heard so far, the
 * `final` ones then the `provisional` ones that may still change; and `said_at`, in seconds from the session's start.
 * It shows no voice, and listening dots until it has words. Sent again with the same id, it replaces the one shown.
 */
export interface LiveLine {
  readonly kind: "live_line";
  readonly id: number;
  readonly final: readonly ShownWord[];
  readonly provisional: readonly ShownWord[];
  readonly said_at: number;
}

/**
 * Tells a Phone that the Live line `id` ended with no words final, so no Saved line replaces it: it shows it no
 * more.
 */
export interface LiveLineEnded {
  readonly kind: "live_line_ended";
  readonly id: number;
}

/**
 * Tells a Phone that each of the Saved lines `lines`, by id, credited to the Voice numbered `was`, is credited to
 * the one numbered `voice` from now on: a person's lines moved to the Voice they turned out to be, every line of
 * `was` if the two were merged. Their words and when they were said are unchanged.
 */
export interface VoiceChanged {
  readonly kind: "voice_changed";
  readonly was: number;
  readonly voice: number;
  readonly lines: readonly number[];
}

/**
 * Tells a Phone that the Voice numbered `voice` has the Voice name `name` from now on: every line it
 * shows credited to that voice shows the name, those shown already too, until it is told another name for it.
 */
export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: number;
  readonly name: string;
}

/**
 * Tells a Phone that moving lines between voices just renamed the Saved lines `lines` and made each of the Bubbles
 * `bubbles` one, each sent before this. The Phone highlights each Bubble for a moment, so a reader sees what changed.
 */
export interface Corrected {
  readonly kind: "corrected";
  readonly lines: readonly number[];
  readonly bubbles: readonly number[];
}

/**
 * Sends a Phone one Bubble to show, in its Target language, as it is now: its `id`, unique in the session; its
 * voice, or 0 until its first Saved line; its `translated` words, then its Partial words, `spoken`, in grey,
 * then the Speaking cue while `speaking`, marked `not_translated` when no Phone speaks its language; and beneath, the
 * words `heard` its translation is of. A Bubble sent again with the same id replaces the one shown.
 */
export interface Bubble {
  readonly kind: "bubble";
  readonly id: number;
  readonly voice: number;
  readonly translated: readonly ShownWord[];
  readonly spoken: readonly ShownWord[];
  readonly heard: readonly ShownWord[];
  readonly speaking: boolean;
  readonly not_translated: boolean;
}

/** Tells a Phone that the Bubble `id` shows no more, as every word it showed was taken back. */
export interface BubbleEnded {
  readonly kind: "bubble_ended";
  readonly id: number;
}

/**
 * Tells a Phone the session's Source languages, `spoken`, in TARGET_LANGUAGES' order, and how many Phones are
 * `here`, as a Phone made the `change`. `language` is the one that Phone speaks, or spoke if it left, None if it is
 * yet to choose; `yours`, whether it is this Phone.
 */
export interface SessionLanguages {
  readonly kind: "session_languages";
  readonly spoken: readonly string[];
  readonly here: number;
  readonly change: "joined" | "left" | "changed";
  readonly language: string | null;
  readonly yours: boolean;
}

/**
 * Tells the Host's Phone that its Group's Enrolled voices couldn't be read, so no one will be recognised or
 * remembered this session.
 */
export interface VoicesNotRead {
  readonly kind: "voices_not_read";
}

/** Tells a Phone that its session has ended, for everyone: nothing more is shown of it. */
export interface SessionEnded {
  readonly kind: "session_ended";
}

/** Every message a Phone is sent on its text connection. */
export type ToPhone = HostsPhone | GuestsPhone | LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed | Corrected | Bubble | BubbleEnded | SessionLanguages | VoicesNotRead | SessionEnded;

/**
 * Each message the Session app sends a Phone on its text connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toPhoneFields = {
  hosts_phone: { invite: "string", audio_path: "string" },
  guests_phone: { audio_path: "string" },
  line_saved: { id: "whole number", voice: "whole number", words: "shown words", said_at: "number", live_line: "whole number" },
  live_line: { id: "whole number", final: "shown words", provisional: "shown words", said_at: "number" },
  live_line_ended: { id: "whole number" },
  voice_changed: { was: "whole number", voice: "whole number", lines: "whole numbers" },
  voice_named: { voice: "whole number", name: "string" },
  corrected: { lines: "whole numbers", bubbles: "whole numbers" },
  bubble: { id: "whole number", voice: "whole number", translated: "shown words", spoken: "shown words", heard: "shown words", speaking: "yes or no", not_translated: "yes or no" },
  bubble_ended: { id: "whole number" },
  session_languages: { spoken: "strings", here: "whole number", change: "session change", language: "string or none", yours: "yes or no" },
  voices_not_read: {},
  session_ended: {},
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

/**
 * The message that arrived as `text` on a Phone's text connection, or undefined when it is no ToPhone,
 * field for field, and the Phone connection refuses it.
 */
export function readToPhone(text: string): ToPhone | undefined {
  return readNamed<ToPhone>(text, toPhoneFields);
}

/**
 * Asks a Phone, on its audio connection, the time on its own clock, to be answered at once with
 * TimingCheckAnswered carrying the same `number`.
 */
export interface TimingCheck {
  readonly kind: "timing_check";
  readonly number: number;
}

/** Every message a Phone is sent on its audio connection. */
export type ToRecorder = TimingCheck;

/**
 * Each message the Session app sends a Phone on its audio connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toRecorderFields = {
  timing_check: { number: "whole number" },
} as const satisfies {
  readonly [Kind in ToRecorder["kind"]]: Readonly<Record<string, FieldType>>;
};

/**
 * The message that arrived as `text` on a Phone's audio connection, or undefined when it is no ToRecorder,
 * field for field, and the Phone connection refuses it.
 */
export function readToRecorder(text: string): ToRecorder | undefined {
  return readNamed<ToRecorder>(text, toRecorderFields);
}

/**
 * Tells the session, as the first message on a Phone's audio connection, that the person tapped to record, and
 * the rate the Phone records at, in samples a second; a rate outside RATES closes the connection as NOT_LET_IN. The
 * Recording starts with the first sample heard after the tap, when the Phone's own clock read `at`, in seconds from
 * any starting point, the same for every message it sends.
 */
export interface TappedToRecord {
  readonly kind: "tapped_to_record";
  readonly rate: number;
  readonly at: number;
}

/**
 * Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
 * when it answered, `at`, in seconds from the same starting point as its TappedToRecord's.
 */
export interface TimingCheckAnswered {
  readonly kind: "timing_check_answered";
  readonly number: number;
  readonly at: number;
}

/** Every message a Phone sends as text on its audio connection. */
export type FromPhone = TappedToRecord | TimingCheckAnswered;

/**
 * Asks the session, on a Phone's text connection, to give the Voice numbered `voice` the Voice name
 * `name`, as someone at the Phone named it.
 */
export interface NameVoice {
  readonly kind: "name_voice";
  readonly voice: number;
  readonly name: string;
}

/**
 * Tells the session, on a Phone's text connection, that its reader says "I speak `language`", one of
 * TARGET_LANGUAGES by its code, from now on: it reads in it, and the session hears it spoken if it may. One naming
 * any other is no message. A Phone that hasn't chosen reads no Bubbles and speaks nothing.
 */
export interface TargetLanguageChosen {
  readonly kind: "reading_language_chosen";
  readonly language: string;
}

/**
 * Asks the session, on the Host's Phone's text connection, to end for everyone, as the Host confirmed. From a
 * Guest's Phone it ends nothing.
 */
export interface EndSession {
  readonly kind: "end_session";
}

/** Every message a Phone sends on its text connection. */
export type FromPhoneOnText = NameVoice | TargetLanguageChosen | EndSession;

/** Every Target language a Phone may choose, by its code, with its name in its own script. */
export const targetLanguages = {
  eng_Latn: "English",
  spa_Latn: "Español",
  por_Latn: "Português",
  ita_Latn: "Italiano",
  fra_Latn: "Français",
  ind_Latn: "Bahasa Indonesia",
  deu_Latn: "Deutsch",
  arb_Arab: "العربية",
  zho_Hans: "中文",
  kor_Hang: "한국어",
  jpn_Jpan: "日本語",
  hin_Deva: "हिन्दी",
  ben_Beng: "বাংলা",
  swh_Latn: "Kiswahili",
  yor_Latn: "Yorùbá",
} as const;

/** The BCP 47 language subtag a browser gives a device set to each Target language, by its code. */
export const targetLanguageDeviceTags = {
  eng_Latn: "en",
  spa_Latn: "es",
  por_Latn: "pt",
  ita_Latn: "it",
  fra_Latn: "fr",
  ind_Latn: "id",
  deu_Latn: "de",
  arb_Arab: "ar",
  zho_Hans: "zh",
  kor_Hang: "ko",
  jpn_Jpan: "ja",
  hin_Deva: "hi",
  ben_Beng: "bn",
  swh_Latn: "sw",
  yor_Latn: "yo",
} as const;

/**
 * One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard. Its
 * first sample's number counts from 0 at the tap, so the next stretch's is this one's plus its length. Its `samples`
 * are at the Recording's rate, one channel; a sample the mic hears past its full scale is sent as the loudest a sample
 * can be, never wrapped round.
 *
 * Made from `samples` as the mic heard them, each from -1 to 1 of its full scale, and returned as the one
 * binary message a Phone sends it as.
 */
export function audioFrame(firstSample: number, samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(4 + samples.length * 2));
  frame.setUint32(0, firstSample, true);
  samples.forEach((sample, index) => {
    const whole = Math.max(-32768, Math.min(Math.round(sample * 32768), 32767));
    frame.setInt16(4 + index * 2, whole, true);
  });
  return frame.buffer;
}

/**
 * A Phone recorder held to its duties on its Phone's audio connection, the same at both ends: the tap is sent
 * first; its samples are numbered from 0 at the tap and run on without a gap; and a timing check is answered at once
 * with its own number.
 */
export interface PhoneRecorder {
  readonly nextSample: number;
}

/**
 * The person tapped to record, and the Phone's mic records at `rate` from when its own clock read `at`: its
 * Phone recorder, which numbers its first sample 0, and what the Phone sends first.
 */
export function tapToRecord(
  rate: number,
  at: number,
): { readonly recorder: PhoneRecorder; readonly message: TappedToRecord } {
  return { recorder: { nextSample: 0 }, message: { kind: "tapped_to_record", rate, at } };
}

/**
 * The mic heard `count` samples, the next stretch since the last: the Phone recorder after it, and the number
 * the stretch is sent with, on from the last.
 */
export function heard(
  recorder: PhoneRecorder,
  count: number,
): { readonly recorder: PhoneRecorder; readonly firstSample: number } {
  return { recorder: { nextSample: recorder.nextSample + count }, firstSample: recorder.nextSample };
}

/** The answer to `check`, sent as soon as it arrived, when the Phone's own clock read `at`. */
export function answerTimingCheck(check: TimingCheck, at: number): TimingCheckAnswered {
  return { kind: "timing_check_answered", number: check.number, at };
}

/**
 * The Bubbles a Phone shows from every Bubble message it was sent so far, in the order they arrived: each until it
 * ends, in the order their ids first arrived.
 */
export function bubblesShown(
  received: readonly (Bubble | BubbleEnded)[],
): readonly Bubble[] {
  const shown = new Map<number, Bubble>();
  for (const bubble of received) {
    switch (bubble.kind) {
      case "bubble":
        shown.set(bubble.id, bubble);
        break;
      case "bubble_ended":
        shown.delete(bubble.id);
        break;
    }
  }
  return [...shown.values()];
}

/** A Phone arriving at the session with its Host pass, to be let in as the Host's Phone. */
export interface ArrivalWithHostPass {
  readonly host_pass: string;
}

/** A Phone arriving at the session with the session's invite, to be let in as a Guest's Phone. */
export interface ArrivalWithInvite {
  readonly invite: string;
}

/** What a Phone arrives at the session with: its Host pass or the session's invite. */
export type Arrival = ArrivalWithHostPass | ArrivalWithInvite;

/** Where a Phone arriving with `arrival` opens its text connection, under the Session address. */
export function arrivalPath(arrival: Arrival): string {
  return `/phone?${new URLSearchParams(Object.entries(arrival))}`;
}

/** The address of the Phone connection at `path` under the Session address `sessionAddress`. */
export function connectionAddress(sessionAddress: string, path: string): string {
  const address = new URL(path, sessionAddress);
  // A Phone connection is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

/**
 * Every way the Session app closes a Phone connection, each named for what the Phone should make of it. It
 * closes with no other, but drops every connection when its session is lost. Its value is the code a Phone gets.
 */
const closeCodes = {
  NOT_LET_IN: 4003,
} as const;

/** The name of a close the Session app makes. */
export type Close = keyof typeof closeCodes;

/** How a Phone connection closed: as a close the Session app makes, by its name, or DROPPED for any other. */
export type ClosedAs = Close | "DROPPED";

/**
 * How a Phone connection that closed with `code` closed: the name of the Session app's close with that code, or
 * DROPPED for any close the Session app doesn't make, such as a network drop or a connection that never opened.
 * The page never sees the number.
 */
export function closedAs(code: number): ClosedAs {
  const named = Object.entries(closeCodes).find(([, closeCode]) => closeCode === code);
  return named === undefined ? "DROPPED" : (named[0] as Close);
}

/**
 * One Phone page ask: where on the Front desk it is asked, how, and each answer it may get, by its kind: the
 * JSON type of each of the answer's other fields. An arriving answer that doesn't match its kind's entry
 * isn't one of the ask's answers.
 */
export interface PhonePageAsk<Answer extends { readonly kind: string }> {
  readonly method: "POST";
  readonly path: string;
  readonly answers: { readonly [Kind in Answer["kind"]]: Readonly<Record<string, FieldType>> };
}

/** The header a Phone page ask carries the Owner pass in; until sign-in, only one carrying it is let in. */
export const ownerPassHeader = "Owner-Pass";

/** The header a Phone asking how its start is going carries its mark in. */
export const markHeader = "Start-Mark";

/** The status the Front desk answers a Phone page ask it doesn't let in with. */
export const notLetInStatus = 401;

/**
 * That the session is starting or live, with the `mark` the Phone keeps to follow its start and get in: the Host
 * mark on the Phone that started it, and on any other a mark that lets it in as a Guest.
 */
export interface Starting {
  readonly kind: "starting";
  readonly mark: string;
}

/** Every answer to the Phone page ask start_session. */
export type SessionStart = Starting;

/** The Phone page ask start_session, answered with a SessionStart. */
export const startSession = {
  method: "POST",
  path: "/sessions",
  answers: {
    starting: { mark: "string" },
  },
} as const satisfies PhonePageAsk<SessionStart>;

/**
 * `answer`, the text the Front desk answered startSession with, as the SessionStart it is, or undefined when it is none
 * of the ask's answers, field for field.
 */
export function readSessionStart(answer: string): SessionStart | undefined {
  return readNamed<SessionStart>(answer, startSession.answers);
}

/** That the session's GPU isn't running yet. */
export interface GettingAGpu {
  readonly kind: "getting_a_gpu";
}

/** That the session's GPU is running, and the session on it isn't ready yet. */
export interface SettingUp {
  readonly kind: "setting_up";
}

/**
 * What sends the Host's Phone into its session: where it connects, the Session address, and the Host pass it
 * arrives with, which works once.
 */
export interface WayIn {
  readonly kind: "way_in";
  readonly session_address: string;
  readonly host_pass: string;
}

/**
 * What sends a Guest's Phone into the session: where it connects, the Session address, and the session's invite
 * it arrives with.
 */
export interface GuestWayIn {
  readonly kind: "guest_way_in";
  readonly session_address: string;
  readonly invite: string;
}

/** That a session couldn't start, with `why` in words for the Host. No GPU was left running. */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** That the mark asked with is for no session starting or live now, as once its session has ended. */
export interface SessionGone {
  readonly kind: "session_gone";
}

/** Every answer to the Phone page ask start_progress. */
export type StartProgress = GettingAGpu | SettingUp | WayIn | GuestWayIn | StartFailed | SessionGone;

/** The Phone page ask start_progress, answered with a StartProgress. */
export const startProgress = {
  method: "POST",
  path: "/sessions/progress",
  answers: {
    getting_a_gpu: {},
    setting_up: {},
    way_in: { session_address: "string", host_pass: "string" },
    guest_way_in: { session_address: "string", invite: "string" },
    start_failed: { why: "string" },
    session_gone: {},
  },
} as const satisfies PhonePageAsk<StartProgress>;

/**
 * `answer`, the text the Front desk answered startProgress with, as the StartProgress it is, or undefined when it is none
 * of the ask's answers, field for field.
 */
export function readStartProgress(answer: string): StartProgress | undefined {
  return readNamed<StartProgress>(answer, startProgress.answers);
}
