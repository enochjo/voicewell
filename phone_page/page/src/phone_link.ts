// Generated from voicewell.phone_link by `uv run python scripts/phone_link_browser_half.py write`. Not edited by hand:
// scripts/check fails when this differs from what the Phone link generates.

/** @public The type of a field of a message or an answer besides its kind, as the Phone link reads it. */
export type FieldType = "string" | "string or none" | "session change" | "number" | "whole number" | "yes or no" | "strings" | "whole numbers" | "receipt" | "receipts";

// Whether `field`, JSON as read, is of each FieldType.
const holds: { readonly [Type in FieldType]: (field: unknown) => boolean } = {
  "string": (field) => typeof field === "string",
  "string or none": (field) => field === null || typeof field === "string",
  "session change": (field) => field === "joined" || field === "left" || field === "changed",
  "number": (field) => typeof field === "number",
  "whole number": (field) => Number.isInteger(field),
  "yes or no": (field) => typeof field === "boolean",
  "strings": (field) => Array.isArray(field) && field.every((one) => typeof one === "string"),
  "whole numbers": (field) => Array.isArray(field) && field.every(Number.isInteger),
  "receipt": (field) => holdsRecord(field, { date: "string", computer: "string", start_up: "string", session: "string", computer_cost: "string", tokens_in: "string", tokens_out: "string", translation_cost: "string", total: "string", credits_before: "string", credits_after: "string", out_of_credits: "yes or no" }),
  "receipts": (field) => Array.isArray(field) && field.every((one) => holdsRecord(one, { date: "string", computer: "string", start_up: "string", session: "string", computer_cost: "string", tokens_in: "string", tokens_out: "string", translation_cost: "string", total: "string", credits_before: "string", credits_after: "string", out_of_credits: "yes or no" })),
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

// Whether `record`, JSON as read, is an object with exactly `fields`, each of its FieldType.
function holdsRecord(record: unknown, fields: Readonly<Record<string, FieldType>>): boolean {
  if (typeof record !== "object" || record === null || Array.isArray(record)) {
    return false;
  }
  const arrived = Object.entries(record);
  return (
    arrived.length === Object.keys(fields).length &&
    arrived.every(([name, field]) => {
      const type = Object.hasOwn(fields, name) ? fields[name] : undefined;
      return type !== undefined && holds[type](field);
    })
  );
}

/** @public
 * Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
 * other Phone that arrives with it in as a Guest's Phone while the session runs, the path under the Session address
 * where this Phone alone opens its audio connection, and the name of the Group the session is held for.
 */
export interface HostsPhone {
  readonly kind: "hosts_phone";
  readonly invite: string;
  readonly audio_path: string;
  readonly group_name: string;
}

/** @public
 * Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
 * where this Phone alone opens its audio connection, and the name of the Group the session is held for.
 */
export interface GuestsPhone {
  readonly kind: "guests_phone";
  readonly audio_path: string;
  readonly group_name: string;
}

/** @public
 * Sends a Phone one Saved line to show: its `id`, unique in the session; the Voice credited with it,
 * numbered from 1; its `words`, in the order said; `said_at`, its first word's start in seconds from the session's
 * start; and the Live line it replaces. A line sent again with the same id replaces the one shown.
 */
export interface LineSaved {
  readonly kind: "line_saved";
  readonly id: number;
  readonly voice: number;
  readonly words: readonly string[];
  readonly said_at: number;
  readonly live_line: number;
}

/** @public
 * Sends a Phone one Live line to show, as it is now: its `id`, unique in the session; its words heard so far, the
 * `final` ones then the `provisional` ones that may still change; and `said_at`, in seconds from the session's start.
 * It shows no voice, and listening dots until it has words. Sent again with the same id, it replaces the one shown.
 */
export interface LiveLine {
  readonly kind: "live_line";
  readonly id: number;
  readonly final: readonly string[];
  readonly provisional: readonly string[];
  readonly said_at: number;
}

/** @public
 * Tells a Phone that the Live line `id` ended with no words final, so no Saved line replaces it: it shows it no
 * more.
 */
export interface LiveLineEnded {
  readonly kind: "live_line_ended";
  readonly id: number;
}

/** @public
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

/** @public
 * Tells a Phone that the Voice numbered `voice` has the Voice name `name` from now on: every line it
 * shows credited to that voice shows the name, those shown already too, until it is told another name for it.
 */
export interface VoiceNamed {
  readonly kind: "voice_named";
  readonly voice: number;
  readonly name: string;
}

/** @public
 * Tells a Phone that moving lines between voices just renamed the Saved lines `lines` and made each of the Bubbles
 * `bubbles` one, each sent before this. For a moment the Phone marks what the move changed of each Bubble it shows,
 * its Voice or else only the words it changed, so a reader sees what changed.
 */
export interface Corrected {
  readonly kind: "corrected";
  readonly lines: readonly number[];
  readonly bubbles: readonly number[];
}

/** @public
 * Sends a Phone one Bubble to show, in its Target language, as it is now: its `id`, shared
 * only with the same speech in other languages; its voice, or 0 until its first Saved line; its `translated` words,
 * then its Partial words, `spoken`, marked as still changing, then the Speaking cue while `speaking`, marked `not_translated` when no Phone speaks its language; and
 * beneath, the words `heard` its translation is of. A Bubble sent again with the same id replaces the one shown.
 */
export interface Bubble {
  readonly kind: "bubble";
  readonly id: number;
  readonly voice: number;
  readonly translated: readonly string[];
  readonly spoken: readonly string[];
  readonly heard: readonly string[];
  readonly speaking: boolean;
  readonly not_translated: boolean;
}

/** @public Tells a Phone that the Bubble `id` shows no more, as every word it showed was taken back. */
export interface BubbleEnded {
  readonly kind: "bubble_ended";
  readonly id: number;
}

/** @public
 * Tells a Phone the session's Source languages, `spoken`, in TARGET_LANGUAGES' order, and how many Phones are
 * `here`, as a Phone made the `change`. `language` is the one that Phone speaks, or spoke if it left, None if it is
 * yet to choose; `yours`, whether it is this Phone, which has by then been sent every Bubble so far in the language it
 * first chose.
 */
export interface SessionLanguages {
  readonly kind: "session_languages";
  readonly spoken: readonly string[];
  readonly here: number;
  readonly change: "joined" | "left" | "changed";
  readonly language: string | null;
  readonly yours: boolean;
}

/** @public
 * Tells the Host's Phone that its Group's Enrolled voices couldn't be read, so no one will be recognised or
 * remembered this session.
 */
export interface VoicesNotRead {
  readonly kind: "voices_not_read";
}

/** @public
 * Tells the Host's Phone, as it is let in and at each change, whether its Credits are `low`, so the session soon
 * ends unless more are bought.
 */
export interface HostsCredits {
  readonly kind: "hosts_credits";
  readonly low: boolean;
}

/** @public Tells a Phone that its session has ended, for everyone: nothing more is shown of it. */
export interface SessionEnded {
  readonly kind: "session_ended";
}

/** @public Every message a Phone is sent on its text connection. */
export type ToPhone = HostsPhone | GuestsPhone | LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed | Corrected | Bubble | BubbleEnded | SessionLanguages | VoicesNotRead | HostsCredits | SessionEnded;

/**
 * Each message the Session app sends a Phone on its text connection, by its kind: the JSON type of each of its
 * other fields. A Phone connection refuses an arriving message that doesn't match its kind's entry.
 */
const toPhoneFields = {
  hosts_phone: { invite: "string", audio_path: "string", group_name: "string" },
  guests_phone: { audio_path: "string", group_name: "string" },
  line_saved: { id: "whole number", voice: "whole number", words: "strings", said_at: "number", live_line: "whole number" },
  live_line: { id: "whole number", final: "strings", provisional: "strings", said_at: "number" },
  live_line_ended: { id: "whole number" },
  voice_changed: { was: "whole number", voice: "whole number", lines: "whole numbers" },
  voice_named: { voice: "whole number", name: "string" },
  corrected: { lines: "whole numbers", bubbles: "whole numbers" },
  bubble: { id: "whole number", voice: "whole number", translated: "strings", spoken: "strings", heard: "strings", speaking: "yes or no", not_translated: "yes or no" },
  bubble_ended: { id: "whole number" },
  session_languages: { spoken: "strings", here: "whole number", change: "session change", language: "string or none", yours: "yes or no" },
  voices_not_read: {},
  hosts_credits: { low: "yes or no" },
  session_ended: {},
} as const satisfies {
  readonly [Kind in ToPhone["kind"]]: Readonly<Record<string, FieldType>>;
};

/** @public
 * The message that arrived as `text` on a Phone's text connection, or undefined when it is no ToPhone,
 * field for field, and the Phone connection refuses it.
 */
export function readToPhone(text: string): ToPhone | undefined {
  return readNamed<ToPhone>(text, toPhoneFields);
}

/** @public
 * Asks a Phone, on its audio connection, the time on its own clock, to be answered at once with
 * TimingCheckAnswered carrying the same `number`.
 */
export interface TimingCheck {
  readonly kind: "timing_check";
  readonly number: number;
}

/** @public Every message a Phone is sent on its audio connection. */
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

/** @public
 * The message that arrived as `text` on a Phone's audio connection, or undefined when it is no ToRecorder,
 * field for field, and the Phone connection refuses it.
 */
export function readToRecorder(text: string): ToRecorder | undefined {
  return readNamed<ToRecorder>(text, toRecorderFields);
}

/** @public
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

/** @public
 * Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
 * when it answered, `at`, in seconds from the same starting point as its TappedToRecord's.
 */
export interface TimingCheckAnswered {
  readonly kind: "timing_check_answered";
  readonly number: number;
  readonly at: number;
}

/** @public Every message a Phone sends as text on its audio connection. */
export type FromPhone = TappedToRecord | TimingCheckAnswered;

/** @public
 * Asks the session, on a Phone's text connection, to give the Voice numbered `voice` the Voice name
 * `name`, as someone at the Phone named it.
 */
export interface NameVoice {
  readonly kind: "name_voice";
  readonly voice: number;
  readonly name: string;
}

/** @public
 * Tells the session, on a Phone's text connection, that its reader chose `language` as My language, one of
 * TARGET_LANGUAGES by its code, from now on: it reads in it, and the session hears it spoken if it may. One naming
 * any other is no message. A Phone that hasn't chosen reads no Bubbles and speaks nothing.
 */
export interface TargetLanguageChosen {
  readonly kind: "reading_language_chosen";
  readonly language: string;
}

/** @public
 * Asks the session, on the Host's Phone's text connection, to end for everyone, as the Host confirmed. From a
 * Guest's Phone it ends nothing.
 */
export interface EndSession {
  readonly kind: "end_session";
}

/** @public Every message a Phone sends on its text connection. */
export type FromPhoneOnText = NameVoice | TargetLanguageChosen | EndSession;

/** @public Every Target language a Phone may choose, by its code, with its name in its own script. */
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
  khm_Khmr: "ខ្មែរ",
} as const;

/** @public The BCP 47 language subtag a browser gives a device set to each Target language, by its code. */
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
  khm_Khmr: "km",
} as const;

/** @public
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

/** @public
 * A Phone recorder held to its duties on its Phone's audio connection, the same at both ends: the tap is sent
 * first; its samples are numbered from 0 at the tap and run on without a gap; and a timing check is answered at once
 * with its own number.
 */
export interface PhoneRecorder {
  readonly nextSample: number;
}

/** @public
 * The person tapped to record, and the Phone's mic records at `rate` from when its own clock read `at`: its
 * Phone recorder, which numbers its first sample 0, and what the Phone sends first.
 */
export function tapToRecord(
  rate: number,
  at: number,
): { readonly recorder: PhoneRecorder; readonly message: TappedToRecord } {
  return { recorder: { nextSample: 0 }, message: { kind: "tapped_to_record", rate, at } };
}

/** @public
 * The mic heard `count` samples, the next stretch since the last: the Phone recorder after it, and the number
 * the stretch is sent with, on from the last.
 */
export function heard(
  recorder: PhoneRecorder,
  count: number,
): { readonly recorder: PhoneRecorder; readonly firstSample: number } {
  return { recorder: { nextSample: recorder.nextSample + count }, firstSample: recorder.nextSample };
}

/** @public The answer to `check`, sent as soon as it arrived, when the Phone's own clock read `at`. */
export function answerTimingCheck(check: TimingCheck, at: number): TimingCheckAnswered {
  return { kind: "timing_check_answered", number: check.number, at };
}

/** @public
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

/** @public A Phone arriving at the session with its Host pass, to be let in as the Host's Phone. */
export interface ArrivalWithHostPass {
  readonly host_pass: string;
}

/** @public A Phone arriving at the session with the session's invite, to be let in as a Guest's Phone. */
export interface ArrivalWithInvite {
  readonly invite: string;
}

/** @public What a Phone arrives at the session with: its Host pass or the session's invite. */
export type Arrival = ArrivalWithHostPass | ArrivalWithInvite;

/** @public Where a Phone arriving with `arrival` opens its text connection, under the Session address. */
export function arrivalPath(arrival: Arrival): string {
  return `/phone?${new URLSearchParams(Object.entries(arrival))}`;
}

/** @public The address of the Phone connection at `path` under the Session address `sessionAddress`. */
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

/** @public The name of a close the Session app makes. */
export type Close = keyof typeof closeCodes;

/** @public How a Phone connection closed: as a close the Session app makes, by its name, or DROPPED for any other. */
export type ClosedAs = Close | "DROPPED";

/** @public
 * How a Phone connection that closed with `code` closed: the name of the Session app's close with that code, or
 * DROPPED for any close the Session app doesn't make, such as a network drop or a connection that never opened.
 * The page never sees the number.
 */
export function closedAs(code: number): ClosedAs {
  const named = Object.entries(closeCodes).find(([, closeCode]) => closeCode === code);
  return named === undefined ? "DROPPED" : (named[0] as Close);
}

/** @public
 * One Phone page ask: where on the Front desk it is asked, how, and each answer it may get, by its kind: the
 * JSON type of each of the answer's other fields. An arriving answer that doesn't match its kind's entry
 * isn't one of the ask's answers.
 */
export interface PhonePageAsk<Answer extends { readonly kind: string }> {
  readonly method: "POST";
  readonly path: string;
  readonly answers: { readonly [Kind in Answer["kind"]]: Readonly<Record<string, FieldType>> };
}

/** @public The header a signed-in Phone carries its sign-in mark in, starting a session or asking whether it is signed in. */
export const signInHeader = "Sign-In-Mark";

/** @public The header signing in carries the ID token Google's sign-in button gave the Phone in. */
export const googleIdTokenHeader = "Google-Id-Token";

/** @public The header starting a session carries the permanent id of the Group it is for in. */
export const groupHeader = "Group";

/** @public The header making a Group carries its name in, percent-encoded as UTF-8, as encodeURIComponent writes it. */
export const groupNameHeader = "Group-Name";

/** @public The header tapping Buy carries the amount tapped in, in US cents. */
export const buyOfferHeader = "Buy-Offer";
/** @public The headers becoming a Member carries the Session address of the session the Phone is in, and its invite, in. */
export const sessionAddressHeader = "Session-Address";
/** @public */
export const inviteHeader = "Invite";

/** @public The header a Phone asking how its start is going carries its mark in. */
export const markHeader = "Start-Mark";

/** @public The status the Front desk answers a Phone page ask it doesn't let in with. */
export const notLetInStatus = 401;

/** @public
 * That the Phone is signed in, as `name`, with `mark`, which it sends to be known as signed in, until it signs
 * out; with its Account's `credits`; the amount `refundable` now, or none; the `history` of its Credits, each line in
 * words, newest first; the Receipt of every session it hosted, newest first; and each offer Buy makes, by its place.
 */
export interface SignedIn {
  readonly kind: "signed_in";
  readonly mark: string;
  readonly name: string;
  readonly credits: string;
  readonly refundable: string | null;
  readonly history: readonly string[];
  readonly receipts: readonly { readonly date: string; readonly computer: string; readonly start_up: string; readonly session: string; readonly computer_cost: string; readonly tokens_in: string; readonly tokens_out: string; readonly translation_cost: string; readonly total: string; readonly credits_before: string; readonly credits_after: string; readonly out_of_credits: boolean }[];
  readonly buy_offers: readonly string[];
}

/** @public That the Phone isn't signed in, and signs in with Google's sign-in button for the client `google_client_id`. */
export interface SignedOut {
  readonly kind: "signed_out";
  readonly google_client_id: string;
}

/** @public Every answer to a Phone page ask answered with a SignInState. */
export type SignInState = SignedIn | SignedOut;

// The fields of each SignInState, by its kind.
const signInStateFields = {
  signed_in: { mark: "string", name: "string", credits: "string", refundable: "string or none", history: "strings", receipts: "receipts", buy_offers: "strings" },
  signed_out: { google_client_id: "string" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the SignInState it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readSignInState(answer: string): SignInState | undefined {
  return readNamed<SignInState>(answer, signInStateFields);
}

/** @public The Phone page ask account, answered with a SignInState. */
export const account = {
  method: "POST",
  path: "/account",
  answers: signInStateFields,
} as const satisfies PhonePageAsk<SignInState>;

/** @public The Phone page ask sign_in, answered with a SignInState. */
export const signIn = {
  method: "POST",
  path: "/sign-in",
  answers: signInStateFields,
} as const satisfies PhonePageAsk<SignInState>;

/** @public The Phone page ask sign_out, answered with a SignInState. */
export const signOut = {
  method: "POST",
  path: "/sign-out",
  answers: signInStateFields,
} as const satisfies PhonePageAsk<SignInState>;

/** @public
 * The Groups an Account is a Member of, in the order made: each one's permanent id in `ids`, and its name at the
 * same place in `names`.
 */
export interface Groups {
  readonly kind: "groups";
  readonly ids: readonly string[];
  readonly names: readonly string[];
}

/** @public Every answer to a Phone page ask answered with a GroupsAnswer. */
export type GroupsAnswer = Groups;

// The fields of each GroupsAnswer, by its kind.
const groupsAnswerFields = {
  groups: { ids: "strings", names: "strings" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the GroupsAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readGroupsAnswer(answer: string): GroupsAnswer | undefined {
  return readNamed<GroupsAnswer>(answer, groupsAnswerFields);
}

/** @public The Phone page ask groups, answered with a GroupsAnswer. */
export const groups = {
  method: "POST",
  path: "/groups",
  answers: groupsAnswerFields,
} as const satisfies PhonePageAsk<GroupsAnswer>;

/** @public That a Group named `name` was made, with the permanent id `group`, its maker its only Member. */
export interface GroupMade {
  readonly kind: "group_made";
  readonly group: string;
  readonly name: string;
}

/** @public Every answer to a Phone page ask answered with a MakeGroupAnswer. */
export type MakeGroupAnswer = GroupMade;

// The fields of each MakeGroupAnswer, by its kind.
const makeGroupAnswerFields = {
  group_made: { group: "string", name: "string" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the MakeGroupAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readMakeGroupAnswer(answer: string): MakeGroupAnswer | undefined {
  return readNamed<MakeGroupAnswer>(answer, makeGroupAnswerFields);
}

/** @public The Phone page ask make_group, answered with a MakeGroupAnswer. */
export const makeGroup = {
  method: "POST",
  path: "/groups/new",
  answers: makeGroupAnswerFields,
} as const satisfies PhonePageAsk<MakeGroupAnswer>;

/** @public
 * That the Account is a Member of the Group named `name`, with the permanent id `group`, the Group of the session
 * its Phone is in.
 */
export interface BecameAMember {
  readonly kind: "became_a_member";
  readonly group: string;
  readonly name: string;
}

/** @public That the Account didn't become a Member, with `why` in words for the Guest. */
export interface MembershipRefused {
  readonly kind: "membership_refused";
  readonly why: string;
}

/** @public Every answer to a Phone page ask answered with a BecomeAMemberAnswer. */
export type BecomeAMemberAnswer = BecameAMember | MembershipRefused;

// The fields of each BecomeAMemberAnswer, by its kind.
const becomeAMemberAnswerFields = {
  became_a_member: { group: "string", name: "string" },
  membership_refused: { why: "string" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the BecomeAMemberAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readBecomeAMemberAnswer(answer: string): BecomeAMemberAnswer | undefined {
  return readNamed<BecomeAMemberAnswer>(answer, becomeAMemberAnswerFields);
}

/** @public The Phone page ask become_a_member, answered with a BecomeAMemberAnswer. */
export const becomeAMember = {
  method: "POST",
  path: "/groups/join",
  answers: becomeAMemberAnswerFields,
} as const satisfies PhonePageAsk<BecomeAMemberAnswer>;

/** @public Where the Phone pays for Credits: Stripe's Checkout page at `address`, which comes back to the Phone page. */
export interface CheckoutOpened {
  readonly kind: "checkout_opened";
  readonly address: string;
}

/** @public Every answer to a Phone page ask answered with a BuyAnswer. */
export type BuyAnswer = CheckoutOpened;

// The fields of each BuyAnswer, by its kind.
const buyAnswerFields = {
  checkout_opened: { address: "string" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the BuyAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readBuyAnswer(answer: string): BuyAnswer | undefined {
  return readNamed<BuyAnswer>(answer, buyAnswerFields);
}

/** @public The Phone page ask buy, answered with a BuyAnswer. */
export const buy = {
  method: "POST",
  path: "/buy",
  answers: buyAnswerFields,
} as const satisfies PhonePageAsk<BuyAnswer>;

/** @public
 * That the Account's unused bought Credits are refunded to the cards they were paid with, all of them and no Gifts,
 * as `text` says in words.
 */
export interface Refunded {
  readonly kind: "refunded";
  readonly text: string;
}

/** @public That the refund is made once the session the Account is hosting ends. */
export interface RefundHeld {
  readonly kind: "refund_held";
}

/** @public Every answer to a Phone page ask answered with a RefundAnswer. */
export type RefundAnswer = Refunded | RefundHeld;

// The fields of each RefundAnswer, by its kind.
const refundAnswerFields = {
  refunded: { text: "string" },
  refund_held: {},
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the RefundAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readRefundAnswer(answer: string): RefundAnswer | undefined {
  return readNamed<RefundAnswer>(answer, refundAnswerFields);
}

/** @public The Phone page ask refund, answered with a RefundAnswer. */
export const refund = {
  method: "POST",
  path: "/refund",
  answers: refundAnswerFields,
} as const satisfies PhonePageAsk<RefundAnswer>;

/** @public That the Account is deleted: its unused bought Credits refunded, and every Phone signed in to it signed out. */
export interface AccountDeleted {
  readonly kind: "account_deleted";
}

/** @public That the Account is deleted once the session it is hosting ends. */
export interface DeletionHeld {
  readonly kind: "deletion_held";
}

/** @public Every answer to a Phone page ask answered with a DeleteAccountAnswer. */
export type DeleteAccountAnswer = AccountDeleted | DeletionHeld;

// The fields of each DeleteAccountAnswer, by its kind.
const deleteAccountAnswerFields = {
  account_deleted: {},
  deletion_held: {},
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the DeleteAccountAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readDeleteAccountAnswer(answer: string): DeleteAccountAnswer | undefined {
  return readNamed<DeleteAccountAnswer>(answer, deleteAccountAnswerFields);
}

/** @public The Phone page ask delete_account, answered with a DeleteAccountAnswer. */
export const deleteAccount = {
  method: "POST",
  path: "/account/delete",
  answers: deleteAccountAnswerFields,
} as const satisfies PhonePageAsk<DeleteAccountAnswer>;

/** @public
 * That the session is starting or live, with the `mark` the Phone keeps to follow its start and get in: the Host
 * mark on the Phone that started it, `hosting` it, and on any other a mark that lets it in as a Guest. From this first
 * answer it carries the session's Session address and the `invite` its Invite link carries, which lets any Phone in as
 * a Guest's while the session starts or runs, so the Host can invite people during the wait.
 */
export interface Starting {
  readonly kind: "starting";
  readonly mark: string;
  readonly hosting: boolean;
  readonly session_address: string;
  readonly invite: string;
}

/** @public That no session was started, and nothing rented, because as many sessions as may run at once already do. */
export interface AllRoomsBusy {
  readonly kind: "all_rooms_busy";
}

/** @public That a session couldn't start, with `why` in words for the Host. No GPU was left running. */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** @public Every answer to a Phone page ask answered with a SessionStart. */
export type SessionStart = Starting | AllRoomsBusy | StartFailed;

// The fields of each SessionStart, by its kind.
const sessionStartFields = {
  starting: { mark: "string", hosting: "yes or no", session_address: "string", invite: "string" },
  all_rooms_busy: {},
  start_failed: { why: "string" },
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the SessionStart it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readSessionStart(answer: string): SessionStart | undefined {
  return readNamed<SessionStart>(answer, sessionStartFields);
}

/** @public The Phone page ask start_session, answered with a SessionStart. */
export const startSession = {
  method: "POST",
  path: "/sessions",
  answers: sessionStartFields,
} as const satisfies PhonePageAsk<SessionStart>;

/** @public
 * That the session's GPU isn't running yet, its start-up having run `elapsed_seconds` of the `expected_seconds`
 * recent start-ups took.
 */
export interface GettingAGpu {
  readonly kind: "getting_a_gpu";
  readonly expected_seconds: number;
  readonly elapsed_seconds: number;
}

/** @public
 * That the session's GPU is running, and the session on it isn't ready yet, its start-up having run
 * `elapsed_seconds` of the `expected_seconds` recent start-ups took.
 */
export interface SettingUp {
  readonly kind: "setting_up";
  readonly expected_seconds: number;
  readonly elapsed_seconds: number;
}

/** @public
 * What sends the Host's Phone into its session: where it connects, the Session address, and the Host pass it
 * arrives with, which works once.
 */
export interface WayIn {
  readonly kind: "way_in";
  readonly session_address: string;
  readonly host_pass: string;
}

/** @public
 * What sends a Guest's Phone into the session: where it connects, the Session address, and the session's invite
 * it arrives with.
 */
export interface GuestWayIn {
  readonly kind: "guest_way_in";
  readonly session_address: string;
  readonly invite: string;
}

/** @public That a session couldn't start, with `why` in words for the Host. No GPU was left running. */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** @public That the mark asked with is for no session starting or live now, as once its session has ended. */
export interface SessionGone {
  readonly kind: "session_gone";
}

/** @public Every answer to a Phone page ask answered with a StartProgress. */
export type StartProgress = GettingAGpu | SettingUp | WayIn | GuestWayIn | StartFailed | SessionGone;

// The fields of each StartProgress, by its kind.
const startProgressFields = {
  getting_a_gpu: { expected_seconds: "whole number", elapsed_seconds: "whole number" },
  setting_up: { expected_seconds: "whole number", elapsed_seconds: "whole number" },
  way_in: { session_address: "string", host_pass: "string" },
  guest_way_in: { session_address: "string", invite: "string" },
  start_failed: { why: "string" },
  session_gone: {},
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the StartProgress it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readStartProgress(answer: string): StartProgress | undefined {
  return readNamed<StartProgress>(answer, startProgressFields);
}

/** @public The Phone page ask start_progress, answered with a StartProgress. */
export const startProgress = {
  method: "POST",
  path: "/sessions/progress",
  answers: startProgressFields,
} as const satisfies PhonePageAsk<StartProgress>;

/** @public That the session the Host asked to end while it started is ending: its GPU, and its billing, stop. */
export interface StartEnded {
  readonly kind: "start_ended";
}

/** @public That the mark asked with is for no session starting or live now, as once its session has ended. */
export interface SessionGone {
  readonly kind: "session_gone";
}

/** @public Every answer to a Phone page ask answered with a EndStartAnswer. */
export type EndStartAnswer = StartEnded | SessionGone;

// The fields of each EndStartAnswer, by its kind.
const endStartAnswerFields = {
  start_ended: {},
  session_gone: {},
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the EndStartAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readEndStartAnswer(answer: string): EndStartAnswer | undefined {
  return readNamed<EndStartAnswer>(answer, endStartAnswerFields);
}

/** @public The Phone page ask end_start, answered with a EndStartAnswer. */
export const endStart = {
  method: "POST",
  path: "/sessions/end",
  answers: endStartAnswerFields,
} as const satisfies PhonePageAsk<EndStartAnswer>;

/** @public The Receipt of the ended session whose Host mark was asked with. */
export interface ReceiptKept {
  readonly kind: "receipt_kept";
  readonly receipt: { readonly date: string; readonly computer: string; readonly start_up: string; readonly session: string; readonly computer_cost: string; readonly tokens_in: string; readonly tokens_out: string; readonly translation_cost: string; readonly total: string; readonly credits_before: string; readonly credits_after: string; readonly out_of_credits: boolean };
}

/** @public
 * That the mark asked with is the Host mark of no session with a Receipt yet: one still starting or live, one just
 * ended but not yet found ended, or none.
 */
export interface ReceiptNotYet {
  readonly kind: "receipt_not_yet";
}

/** @public Every answer to a Phone page ask answered with a ReceiptAnswer. */
export type ReceiptAnswer = ReceiptKept | ReceiptNotYet;

// The fields of each ReceiptAnswer, by its kind.
const receiptAnswerFields = {
  receipt_kept: { receipt: "receipt" },
  receipt_not_yet: {},
} as const;

/** @public
 * `answer`, the text the Front desk answered a Phone page ask with, as the ReceiptAnswer it is, or undefined when it
 * is none of the ask's answers, field for field.
 */
export function readReceiptAnswer(answer: string): ReceiptAnswer | undefined {
  return readNamed<ReceiptAnswer>(answer, receiptAnswerFields);
}

/** @public The Phone page ask session_receipt, answered with a ReceiptAnswer. */
export const sessionReceipt = {
  method: "POST",
  path: "/sessions/receipt",
  answers: receiptAnswerFields,
} as const satisfies PhonePageAsk<ReceiptAnswer>;
