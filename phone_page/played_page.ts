import { expect } from "vitest";
import type { ConversationShown } from "./page/src/core/conversation";
import type { Effect } from "./page/src/core/effect";
import { endedShown } from "./page/src/core/ending";
import type { Answered, AnswerTo, Asked, AskName } from "./page/src/core/front_desk";
import type { Happening } from "./page/src/core/happening";
import { eachToDo, type PageHeld, type PageStep as Step } from "./page/src/core/held";
import { inviteShown } from "./page/src/core/invitation";
import { pageShown } from "./page/src/core/joining";
import { type Kept, keptAfter, NOTHING_KEPT, readKept } from "./page/src/core/kept";
import { membershipShown } from "./page/src/core/membership";
import { menuShown } from "./page/src/core/menu";
import type { ProblemShown } from "./page/src/core/problems";
import { sessionShown } from "./page/src/core/session";
import { startUpShown } from "./page/src/core/start_up";
import { pageOpened, pageAfter as stepped } from "./page/src/core/whole_page";
import {
  type AccountShown,
  asks,
  records as frontDesks,
  type Group,
  type Member,
  type Receipt,
  type VoiceInGroup,
  type YourSession,
} from "./page/src/wire/front_desk_asks";
import { type OneOf, oneOf, read } from "./page/src/wire/read";
import {
  type LanguagesChanged,
  languageChosen,
  records as sessions,
  type ToPhone,
} from "./page/src/wire/session_messages";
import { clock } from "./page/src/world/clock";

function played(step: Step): { readonly page: PageHeld; readonly effects: readonly Effect[] } {
  const effects: Effect[] = [];
  eachToDo(step, (effect) => effects.push(effect));
  return { page: step.page, effects };
}

export type PageStep = ReturnType<typeof played>;

export const pageAfter = (page: PageHeld, happening: Happening): PageStep => played(stepped(page, happening));

export const FRONT_DESK = "https://voicewell.test/";

const storedAs = (kept: Kept) => readKept(JSON.stringify(kept));

export function opened(address: string, languages: readonly string[] = [], kept: Partial<Kept> = {}): PageStep {
  return played(pageOpened({ address: new URL(address), languages, kept: storedAs({ ...NOTHING_KEPT, ...kept }) }));
}

export const asking = (asked: Asked) => ({ kind: "ask_front_desk", asked });

export const askingAfter = (seconds: number, asked: Asked) => ({
  kind: "later",
  seconds,
  happening: { kind: "time_to_ask", asked },
});

export function answered<Name extends AskName>(asked: Asked<Name>, answer: AnswerTo<Name> | null, at = 0): Answered {
  return { kind: "front_desk_answered", asked, text: answer === null ? null : JSON.stringify(answer), at };
}

function readAs<One extends { readonly kind: string }>(one: object, reads: OneOf<One>): One {
  const found = read(JSON.stringify(one), reads);
  if (found === null) {
    throw new Error(`Nothing on the wire reads ${JSON.stringify(one)}`);
  }
  return found;
}

const askedAs: { readonly [Name in AskName]: { readonly asked: OneOf<Asked<Name>> } } = asks;

export const askOf = <Name extends AskName>(kind: Name, fields: object): Asked<Name> =>
  readAs({ kind, ...fields }, askedAs[kind].asked);

export const groupOf = (id: number, name: string): Group =>
  readAs({ kind: "group", id, name }, oneOf<Group>(frontDesks, ["group"]));

export const memberOf = (fields: object): Member =>
  readAs({ kind: "member", ...fields }, oneOf<Member>(frontDesks, ["member"]));

export const voiceOf = (fields: object): VoiceInGroup =>
  readAs({ kind: "voice_in_group", ...fields }, oneOf<VoiceInGroup>(frontDesks, ["voice_in_group"]));

export const receiptOf = (fields: object): Receipt => readAs(fields, oneOf<Receipt>(frontDesks, ["receipt"]));

const accountOf = (fields: object): AccountShown => readAs(fields, oneOf<AccountShown>(frontDesks, ["account_shown"]));

export const turn = (id: number) =>
  readAs(
    { kind: "bubble_gone", id },
    oneOf<Extract<ToPhone, { readonly kind: "bubble_gone" }>>(sessions, ["bubble_gone"]),
  ).id;

const languageOf = (language: string) => readAs({ kind: "language_chosen", language }, languageChosen).language;

export const ENGLISH = languageOf("eng_Latn");
export const KOREAN = languageOf("kor_Hang");
export const KHMER = languageOf("khm_Khmr");
export const SPANISH = languageOf("spa_Latn");

export const SAMS_SIGN_IN = askOf("sign_out", { sign_in: "sign-in-mark-1" }).sign_in;
export const seeAccount = { kind: "see_account", sign_in: SAMS_SIGN_IN } as const;
export const seeNobodys = { kind: "see_account", sign_in: null } as const;
export const followAsHost = askOf("follow_start", { key: "host-key-1" });
export const followAsGuest = askOf("follow_start", { key: "guest-key-1" });
export const HOSTS_KEY = followAsHost.key;
export const GUESTS_KEY = followAsGuest.key;
export const endIt = askOf("end_or_cancel", { host_key: "host-key-1" });
export const seeReceipt = askOf("see_receipt", { host_key: "host-key-1" });

export const trial = groupOf(1, "Trial");
export const bookClub = groupOf(2, "Book club");

export function samsPage(languages: readonly string[] = ["en-GB"], kept: Partial<Kept> = {}): PageHeld {
  return signedInAsSam({}, kept, languages).page;
}

export function hostStarting() {
  return pageAfter(samsPage(), { kind: "start_tapped", key: "host-key-1", at: 0 });
}

export const start = askOf("start_session", { sign_in: SAMS_SIGN_IN, group: 1, host_key: "host-key-1" });

export function startAnswered(page: PageHeld, answer: AnswerTo<"start_session"> | null) {
  return pageAfter(page, answered(start, answer));
}

const yourSession = oneOf<YourSession>(frontDesks, ["your_session"]);

const sessionAs = (role: Pick<YourSession, "hosting">): YourSession =>
  readAs({ kind: "your_session", ...role, guest_key: "guest-key-1", group_name: "Book club" }, yourSession);

export const HOSTS_SESSION = sessionAs({ hosting: true });
export const GUESTS_SESSION = sessionAs({ hosting: false });

export function openedAgain(address: string, ...steps: readonly PageStep[]): PageStep {
  const kept = steps
    .flatMap(({ effects }) => effects)
    .reduce<Kept>(
      (soFar, effect) => (effect.kind === "keep" || effect.kind === "forget_key" ? keptAfter(soFar, effect) : soFar),
      { ...NOTHING_KEPT, signIn: SAMS_SIGN_IN },
    );
  return played(pageOpened({ address: new URL(address), languages: ["en-GB"], kept: storedAs(kept) }));
}

export function hostStartingUp() {
  return startAnswered(hostStarting().page, HOSTS_SESSION);
}

export function progressed(page: PageHeld, answer: AnswerTo<"follow_start"> | null, at = 0) {
  return afterAll(
    page,
    [followAsHost, followAsGuest].map((asked) => answered(asked, answer, at)),
  );
}

interface HowFar {
  readonly expected: number;
  readonly elapsed: number;
  readonly hosting?: boolean;
}

export function settingUpFor(stage: "renting" | "setting_up", { expected, elapsed, hosting = true }: HowFar) {
  return {
    kind: "on_its_way",
    session: hosting ? HOSTS_SESSION : GUESTS_SESSION,
    stage,
    expected_seconds: expected,
    elapsed_seconds: elapsed,
  } as const;
}

const readyFor = (session: YourSession) =>
  ({ kind: "ready", session, address: "https://session.voicewell.test" }) as const;
export const hostsWayIn = readyFor(HOSTS_SESSION);
export const guestsWayIn = readyFor(GUESTS_SESSION);
export const isOver = { kind: "session_over", was_live: false } as const;

export function hostJoining() {
  return progressed(hostStartingUp().page, hostsWayIn);
}

export const letIn = { kind: "let_in", audio_key: "audio-key-1" };
export const letInAgain = { kind: "let_in", audio_key: "audio-key-2" };

export function hostInSession() {
  return told(hostJoining().page, [letIn]);
}

export const INVITE_LINK = "https://voicewell.test/#key=guest-key-1";

export function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(INVITE_LINK, deviceLanguages).page, guestsWayIn);
}

export function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return told(guestJoining(deviceLanguages).page, [letIn]);
}

export function earlyGuest(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(
    opened(INVITE_LINK, deviceLanguages).page,
    settingUpFor("renting", { expected: 200, elapsed: 1, hosting: false }),
    1,
  );
}

export function recording(page: PageHeld): PageStep {
  return pageAfter(page, { kind: "recorder_started", rate: 48_000, at: 3 });
}

export function guestReading(): PageStep {
  return pageAfter(guestChoosing().page, { kind: "join_tapped", mic: false });
}

export function guestRecording(): PageHeld {
  return recording(pageAfter(guestChoosing().page, { kind: "join_tapped", mic: true }).page).page;
}
export function readyToRecord() {
  return pageAfter(guestRecording(), { kind: "mic_tapped" });
}

export function hostRecording() {
  return recording(pageAfter(hostInSession().page, { kind: "join_tapped", mic: true }).page);
}

export const askingForTheMic = {
  kind: "record",
  connection: "audio",
  mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  address: "wss://session.voicewell.test/phone/audio",
};

export function tellingLanguage(language: string) {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

export const conversationOn = (page: PageHeld) => sessionShown(page).conversation;
export function conversationOf(page: PageHeld): ConversationShown {
  const conversation = conversationOn(told(page, [caughtUp]).page);
  if (conversation === null) {
    throw new Error("The page shows no conversation");
  }
  return conversation;
}

export function bubbleOf({ id, caption }: { readonly id: number; readonly caption: string }) {
  return { kind: "bubble", id, caption, heard: null, progress: "written" };
}

function afterAll(page: PageHeld, happenings: readonly Happening[]): PageStep {
  return happenings.reduce<PageStep>(
    (soFar, happening) => {
      const step = pageAfter(soFar.page, happening);
      return { page: step.page, effects: [...soFar.effects, ...step.effects] };
    },
    { page, effects: [] },
  );
}

export function told(page: PageHeld, messages: readonly object[]): PageStep {
  return afterAll(
    page,
    messages.map((message) => ({ kind: "message_arrived", text: JSON.stringify(message) })),
  );
}

export function dropped(page: PageHeld): PageStep {
  return pageAfter(page, { kind: "connection_closed" });
}

export const caughtUp = { kind: "caught_up" };

export function saidBy(voice: number | null, ...bubbles: readonly number[]) {
  return { kind: "said_by", voice, bubbles };
}

export function languagesChanged(changed: Omit<LanguagesChanged, "kind">) {
  return { kind: "languages_changed", ...changed };
}

export function feedOf(conversation: ConversationShown | null): readonly string[] {
  if (conversation === null) {
    throw new Error("The page shows no feed");
  }
  return conversation.feed.map((item) => (item.kind === "note" ? item.text : item.bubble.words));
}

export function invitedOn(page: PageHeld) {
  const shown = pageShown(page);
  return shown.kind === "invited" ? shown.invited : null;
}

export const inviteOn = (page: PageHeld): ReturnType<typeof inviteShown> => inviteShown(page, new URL(FRONT_DESK));
export const memberOn = (page: PageHeld): ReturnType<typeof membershipShown> =>
  menuShown(page) === null ? null : membershipShown(page);

export function statusOn(page: PageHeld, at = 0): string | null {
  const shown = startUpShown(page, at);
  return shown?.kind === "filling" ? shown.status : null;
}

export const inSeoul = { zone: "Asia/Seoul", momentWritten: clock.momentWritten };

export function endOn(page: PageHeld): ReturnType<typeof endedShown> {
  return endedShown(page, inSeoul);
}

export const oncePreparingRead = (page: PageHeld): PageHeld => pageAfter(page, { kind: "preparing_read" }).page;

export function receiptLineOn(page: PageHeld) {
  const ended = endOn(page);
  return ended.kind === "hosts" ? ended.said.find((line) => line.kind === "here" || !line.over) : null;
}

function problemsOn(page: PageHeld): readonly ProblemShown[] {
  const problems = sessionShown(page).underWay?.problems ?? null;
  if (problems === null) {
    throw new Error("The page shows no session that could have a problem");
  }
  return problems;
}

export const wrongOn = (page: PageHeld) => problemsOn(page).map(({ kind }) => kind);

export const micLineOn = (page: PageHeld) => problemsOn(page).find(({ kind }) => kind === "mic")?.line ?? null;

export function putRight(page: PageHeld): PageStep {
  const tapped = problemsOn(page).find(({ button }) => button.tapped !== null)?.button.tapped;
  if (!tapped) {
    throw new Error("Voicewell offers no button to tap");
  }
  return pageAfter(page, tapped);
}

export const something = expect.stringMatching(/\S/);

export function doneWithBytes(step: PageStep): readonly object[] {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

export const aReceipt = receiptOf({
  kind: "receipt",
  group: "Trial",
  started_at: "2026-12-18T03:00:00+00:00",
  ended_at: "2026-12-18T04:16:00+00:00",
  graphics_card: "L4",
  hourly_price: "$0.80",
  start_up_minutes: 2,
  start_up_cost: "$0.03",
  session_minutes: 74,
  session_cost: "$0.98",
  translator: "Haiku 5.5",
  input_tokens: 6_000_000,
  input_price: "$0.10",
  output_tokens: 460_000,
  output_price: "$0.50",
  translation_cost: "$0.83",
  total: "$1.84",
  credits_before: "$14.24",
  credits_after: "$12.40",
  out_of_credits: false,
});

export const samsAccount = (standing: object = {}): AccountShown =>
  accountOf({
    kind: "account_shown",
    sign_in: SAMS_SIGN_IN,
    groups: [trial, bookClub],
    voices: [],
    members: [],
    credits: "$5.25",
    refundable: null,
    refunded: null,
    receipts: [],
    buy_offers: [],
    buy_terms: "",
    ...standing,
  });

export const signedOut = { kind: "signed_out", google_client_id: "client-1" } as const;

export function signedInAsSam(
  standing: object = {},
  kept: Partial<Kept> = {},
  languages: readonly string[] = ["en-GB"],
): PageStep {
  const { page } = opened(FRONT_DESK, languages, { signIn: SAMS_SIGN_IN, ...kept });
  return pageAfter(page, answered(seeAccount, samsAccount(standing)));
}
