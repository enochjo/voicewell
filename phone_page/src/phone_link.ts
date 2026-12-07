// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates (ADR 111).

/** The type of a field of a message or an answer besides its kind, as the Phone link reads it. */
export type FieldType = "string" | "number" | "whole number" | "whole numbers";

// Whether `field`, JSON as read, is of each FieldType.
const holds: { readonly [Type in FieldType]: (field: unknown) => boolean } = {
  "string": (field) => typeof field === "string",
  "number": (field) => typeof field === "number",
  "whole number": (field) => Number.isInteger(field),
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
 * Sends a Phone one Saved line to show: its `id`, which no other Saved line of the session has; the Temporary
 * voice credited with it, numbered from 1; its `words`, each followed by one space but the last; when it was said,
 * `said_at`, its first word's start on the session's clock, in seconds from the session's start; and the id of the
 * Live line it replaces, `live_line`, whose final words are its words. A line sent again with the same id replaces
 * the one shown.
 */
export interface LineSaved {
  readonly kind: "line_saved";
  readonly id: number;
  readonly voice: number;
  readonly words: string;
  readonly said_at: number;
  readonly live_line: number;
}

/**
 * Sends a Phone one Live line to show, as it is now: its `id`, which no other Live line of the session has; its
 * words heard so far, those that are `final` and then those that may still change, `provisional`, each followed by
 * one space but the last; and when it was said, `said_at`, on the session's clock in seconds from the session's
 * start. It shows no voice (ADR 121). With no words yet, it shows listening dots. A Live line sent again with the
 * same id replaces the one shown, until its Saved line replaces it or it ends.
 */
export interface LiveLine {
  readonly kind: "live_line";
  readonly id: number;
  readonly final: string;
  readonly provisional: string;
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
 * Tells a Phone that every Saved line it shows credited to the Temporary voice numbered `was` is credited to the
 * one numbered `voice` from now on, as the two were joined; its words and when it was said are unchanged
 * (ADR 121).
 */
export interface VoiceChanged {
  readonly kind: "voice_changed";
  readonly was: number;
  readonly voice: number;
}

/**
 * Tells a Phone that the Temporary voice numbered `voice` has the Voice name `name` from now on: every line it
 * shows credited to that voice shows the name, those shown already too, until it is told another name for it
 * (spec #470).
 */
export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: number;
  readonly name: string;
}

/**
 * Tells a Phone that the Correction pass just changed who said the Saved lines `lines`, by id, each sent again
 * before this, and the Bubbles `bubbles`, by id: it highlights each for a moment, so a reader sees what changed
 * (spec #531).
 */
export interface Corrected {
  readonly kind: "corrected";
  readonly lines: readonly number[];
  readonly bubbles: readonly number[];
}

/**
 * Sends a Phone one Bubble to show, in the Reading language it reads, as it is now: its `id`, which no other
 * Bubble of the session has; the Temporary voice it is credited with, numbered from 1, or 0 for none, as it shows
 * none until its first Saved line; its `translated` words, and after them the `spoken` words not yet translated, as
 * heard, shown in grey; and the words heard before those, `heard`, whose translation is asked for or shown,
 * shown in small text beneath, so a reader can check a translation against what was said; each followed by one space but the last. A
 * Bubble sent again with the same id replaces the one shown (ADR 121).
 */
export interface Bubble {
  readonly kind: "bubble";
  readonly id: number;
  readonly voice: number;
  readonly translated: string;
  readonly spoken: string;
  readonly heard: string;
}

/** Tells a Phone that the Bubble `id` shows no more, as every word it showed was taken back. */
export interface BubbleEnded {
  readonly kind: "bubble_ended";
  readonly id: number;
}

/** Every message a Phone is sent on its text connection. */
export type ToPhone = HostsPhone | GuestsPhone | LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed | Corrected | Bubble | BubbleEnded;

/**
 * Each message the Session app sends a Phone on its text connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toPhoneFields = {
  hosts_phone: { invite: "string", audio_path: "string" },
  guests_phone: { audio_path: "string" },
  line_saved: { id: "whole number", voice: "whole number", words: "string", said_at: "number", live_line: "whole number" },
  live_line: { id: "whole number", final: "string", provisional: "string", said_at: "number" },
  live_line_ended: { id: "whole number" },
  voice_changed: { was: "whole number", voice: "whole number" },
  voice_named: { voice: "whole number", name: "string" },
  corrected: { lines: "whole numbers", bubbles: "whole numbers" },
  bubble: { id: "whole number", voice: "whole number", translated: "string", spoken: "string", heard: "string" },
  bubble_ended: { id: "whole number" },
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
 * the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 120), from 8,000 to 96,000; a Phone that
 * states any other has its audio connection closed as NOT_LET_IN. The Phone's Recording starts here: its first sample
 * is the first it heard after the tap, which it heard when its own clock read `at`.
 *
 * A Phone's own clock reads in seconds from any starting point it likes, the same one for every message it sends.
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
 * Asks the session, on a Phone's text connection, to give the Temporary voice numbered `voice` the Voice name
 * `name`, as someone at the Phone named it (spec #470).
 */
export interface NameVoice {
  readonly kind: "name_voice";
  readonly voice: number;
  readonly name: string;
}

/**
 * Tells the session, on a Phone's text connection, that its reader reads in `language`, one of
 * READING_LANGUAGES by its code, from now on; one naming any other is no message. A Phone that hasn't chosen reads
 * UNCHOSEN_READING_LANGUAGE.
 */
export interface ReadingLanguageChosen {
  readonly kind: "reading_language_chosen";
  readonly language: string;
}

/** Every message a Phone sends on its text connection. */
export type FromPhoneOnText = NameVoice | ReadingLanguageChosen;

/** Every Reading language a Phone may choose, by its code, with its name in its own script. */
export const readingLanguages = {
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

/**
 * One stretch of a Phone's Recording, sent on its audio connection after TappedToRecord, in the order heard.
 *
 * Its first sample's number counts its place within the Recording, counting from 0 at the tap, so the next stretch's
 * is this one's plus its length. Its `samples` are at the Recording's rate, one channel, each a whole number from
 * -32768 to 32767, the mic's full scale being 32768; a sample the mic hears past its full scale is sent as the nearer
 * of those two, never wrapped round. It is sent as one binary message: its first sample's number in 4 bytes, then
 * each sample in 2, every number little-endian, whatever the machine.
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
 * A Phone recorder held to its duties on its Phone's audio connection, stated once here for both halves of the
 * Phone link, so the Phone page's pure piece and the Stand-in Phone both follow them: the tap goes first, as
 * TappedToRecord, so a Phone recorder exists only once it is sent; then its samples are numbered from 0 at the tap and
 * run on without a gap, each stretch sent starting where the last one ended; and a timing check is answered at once
 * with its own number.
 *
 * Each duty gives what the Phone sends and, where its numbering moves on, the Phone recorder after it. The browser
 * half is generated from this definition.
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

/** A line a Phone shows: a Saved line, or a Live line still being heard. */
export type LineShown = LineSaved | LiveLine;

/**
 * The lines a Phone shows, from every line message it was sent so far, `received`, in the order they arrived:
 * each Saved line replacing any Saved line that arrived before it with its id, and the Live line it names; each Live
 * line replacing any Live line that arrived before it with its id, until its Saved line replaces it or it ends; and
 * each voice change crediting every Saved line that arrived before it in one voice to another. All are in the order
 * said, and lines said at the same moment Saved lines first, each kind in the order of its ids. The Phone page's
 * pure piece and the Stand-in Phone both show by it; the browser half is generated from it.
 */
export function linesShown(
  received: readonly (LineShown | LiveLineEnded | VoiceChanged)[],
): readonly LineShown[] {
  const saved = new Map<number, LineSaved>();
  const live = new Map<number, LiveLine>();
  for (const line of received) {
    switch (line.kind) {
      case "line_saved":
        saved.set(line.id, line);
        live.delete(line.live_line);
        break;
      case "live_line":
        live.set(line.id, line);
        break;
      case "live_line_ended":
        live.delete(line.id);
        break;
      case "voice_changed":
        for (const [id, shown] of saved) {
          if (shown.voice === line.was) {
            saved.set(id, { ...shown, voice: line.voice });
          }
        }
        break;
    }
  }
  // Of lines said at the same moment, Saved lines first, each kind in the order of its ids.
  const isLive = (line: LineShown) => Number(line.kind === "live_line");
  return [...saved.values(), ...live.values()].sort(
    (one, other) => one.said_at - other.said_at || isLive(one) - isLive(other) || one.id - other.id,
  );
}

/**
 * The Bubbles a Phone shows, from every Bubble message it was sent so far, `received`, in the order they arrived:
 * each Bubble replacing any that arrived before it with its id, until it ends, in the order their ids first arrived
 * (ADR 121). The Phone page's pure piece and the Stand-in Phone both show by it; the browser half is generated from
 * it.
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
 * Every way the Session app closes a Phone connection, each named for what the Phone should make of it;
 * the Session app closes with no other, but drops every connection when its session is lost (ADR 120). Its value is
 * the close's code, as a Phone receives it.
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

/** The status the Front desk answers a Phone page ask it doesn't let in with. */
export const notLetInStatus = 401;

/**
 * What sends the Host's Phone into a session: where it connects, the Session address, and the Host pass it
 * arrives with.
 */
export interface WayIn {
  readonly kind: "way_in";
  readonly session_address: string;
  readonly host_pass: string;
}

/** That a session couldn't start, with `why` in words for the Host. No GPU was left running. */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** Every answer to the Phone page ask start_session. */
export type SessionStart = WayIn | StartFailed;

/** The Phone page ask start_session, answered with a SessionStart. */
export const startSession = {
  method: "POST",
  path: "/sessions",
  answers: {
    way_in: { session_address: "string", host_pass: "string" },
    start_failed: { why: "string" },
  },
} as const satisfies PhonePageAsk<SessionStart>;

/**
 * `answer`, the text the Front desk answered startSession with, as the SessionStart it is, or undefined when it is none
 * of the ask's answers, field for field.
 */
export function readSessionStart(answer: string): SessionStart | undefined {
  return readNamed<SessionStart>(answer, startSession.answers);
}
