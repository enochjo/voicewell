import { expect } from "vitest";
import type { ConversationShown } from "./page/src/core/conversation";
import { type EndedShown, endedShown } from "./page/src/core/ending";
import type { Answered, AnswerTo, Asked, AskName } from "./page/src/core/front_desk";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { pageShown } from "./page/src/core/joining";
import { type Kept, keeping, keptAfter } from "./page/src/core/kept";
import type { MembershipShown } from "./page/src/core/membership";
import { menuShown } from "./page/src/core/menu";
import type { ProblemShown } from "./page/src/core/problems";
import { sessionShown } from "./page/src/core/session";
import { startUpShown } from "./page/src/core/start_up";
import { type PageStep, pageAfter, pageOpened } from "./page/src/core/whole_page";
import { plain } from "./page/src/core/words";
import type { AccountId, AccountShown, GroupId, Money, SignInMark, VoiceId } from "./page/src/wire/front_desk_asks";
import type { GuestKey, HostKey } from "./page/src/wire/keys";
import { named } from "./page/src/wire/read";
import type { AudioKey, TurnId, Words } from "./page/src/wire/session_messages";
import { clock } from "./page/src/world/clock";

export const FRONT_DESK = "https://voicewell.test/";

export function opened(address: string, languages: readonly string[] = [], kept: Partial<Kept> = {}): PageStep {
  return pageOpened({ address, languages, kept: keptAfter(null, keeping(kept)) });
}

export function asking(asked: Asked, after = 0) {
  return { kind: "ask_front_desk", asked, after };
}

export function answered<Name extends AskName>(asked: Asked<Name>, answer: AnswerTo<Name> | null, at = 0): Answered {
  return { kind: "front_desk_answered", asked, text: answer === null ? null : JSON.stringify(answer), askedAt: at, at };
}

export const askedEarlier = (answer: Answered): Answered => ({ ...answer, askedAt: answer.askedAt - 1 });

export const SAMS_SIGN_IN = named<SignInMark>("sign-in-mark-1");
export const HOST_KEY = named<HostKey>("host-key-1");
export const NEXT_HOST_KEY = named<HostKey>("host-key-2");
export const GUEST_KEY = named<GuestKey>("guest-key-1");
export const AUDIO_KEY = named<AudioKey>("audio-key-1");
export const NEXT_AUDIO_KEY = named<AudioKey>("audio-key-2");
export const groupId = (id: number) => named<GroupId>(id);
export const accountId = (id: number) => named<AccountId>(id);
export const voiceId = (id: string) => named<VoiceId>(id);
export const turn = (id: number) => named<TurnId>(id);
export const seeAccount = { kind: "see_account", sign_in: SAMS_SIGN_IN } as const;
export const seeSpeechModels = { kind: "see_speech_models", sign_in: SAMS_SIGN_IN } as const;
export const seeNobodys = { kind: "see_account", sign_in: null } as const;
export const followAsHost = { kind: "follow_start", key: HOST_KEY } as const;
export const followAsGuest = { kind: "follow_start", key: GUEST_KEY } as const;
export const endIt = { kind: "end_or_cancel", host_key: HOST_KEY } as const;
export const seeReceipt = { kind: "see_receipt", host_key: HOST_KEY } as const;

export const trial = { kind: "group", id: groupId(1), name: "Trial" } as const;
export const bookClub = { kind: "group", id: groupId(2), name: "Book club" } as const;

export function samsPage(languages: readonly string[] = ["en-GB"], kept: Partial<Kept> = {}): PageHeld {
  return signedInAsSam({}, kept, languages).page;
}

export function hostStarting() {
  return pageAfter(samsPage(), { kind: "start_tapped", key: HOST_KEY, at: 0 });
}

export const start = {
  kind: "start_session",
  sign_in: SAMS_SIGN_IN,
  group: groupId(1),
  host_key: HOST_KEY,
  speech_models: null,
} as const;

export function startAnswered(page: PageHeld, answer: AnswerTo<"start_session"> | null) {
  return pageAfter(page, answered(start, answer));
}

export const yours = (hosting: boolean) => {
  const its = { guest_key: GUEST_KEY, group_name: "Book club" } as const;
  return hosting
    ? ({ kind: "hosting", host_key: HOST_KEY, costs_credits: true, ...its } as const)
    : ({ kind: "visiting", ...its } as const);
};

export function openedAgain(address: string, ...steps: readonly PageStep[]): PageStep {
  const kept = steps
    .flatMap(({ effects }) => effects)
    .reduce<string | null>(
      (soFar, effect) => (effect.kind === "keep" || effect.kind === "forget_key" ? keptAfter(soFar, effect) : soFar),
      keptAfter(null, keeping({ signIn: SAMS_SIGN_IN })),
    );
  return pageOpened({ address, languages: ["en-GB"], kept });
}

export function hostStartingUp() {
  return startAnswered(hostStarting().page, yours(true));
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
    session: yours(hosting),
    stage,
    expected_seconds: expected,
    elapsed_seconds: elapsed,
  } as const;
}

const readyFor = (hosting: boolean) =>
  ({ kind: "ready", session: yours(hosting), address: "https://session.voicewell.test" }) as const;
export const hostsWayIn = readyFor(true);
export const guestsWayIn = readyFor(false);
export const isOver = { kind: "session_over", was_live: false } as const;

export function hostJoining() {
  return progressed(hostStartingUp().page, hostsWayIn);
}

export const letIn = { kind: "let_in", audio_key: AUDIO_KEY };
export const letInAgain = { kind: "let_in", audio_key: NEXT_AUDIO_KEY };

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

export function guestRecording(): PageHeld {
  return recording(pageAfter(guestChoosing().page, { kind: "join_tapped" }).page).page;
}
export function readyToRecord() {
  return pageAfter(guestRecording(), { kind: "mic_tapped" });
}

export function hostRecording() {
  return recording(pageAfter(hostInSession().page, { kind: "join_tapped" }).page);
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

export function connecting(key: string) {
  return {
    kind: "connect",
    connection: "text",
    address: "wss://session.voicewell.test/phone",
    first: { kind: "arrived", key },
  };
}

export const conversationOn = (page: PageHeld) => sessionShown(page).conversation;

export function conversationOf(page: PageHeld): ConversationShown {
  const conversation = conversationOn(told(page, [caughtUp]).page);
  if (conversation === null) {
    throw new Error("The page shows no conversation");
  }
  return conversation;
}

export const sure = (says: string): Words => (says === "" ? [] : [{ kind: "part", says, in_doubt: false }]);

export function bubbleOf({ id, caption }: { readonly id: number; readonly caption: string }) {
  return { kind: "bubble", id, caption: sure(caption), heard: null, progress: "written" };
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

export function onceWaited(page: PageHeld, { effects }: PageStep): PageHeld {
  return afterAll(
    page,
    effects.flatMap((effect) => (effect.kind === "later" ? [effect.happening] : [])),
  ).page;
}

export function told(page: PageHeld, messages: readonly object[]): PageStep {
  return afterAll(
    page,
    messages.map((message) => ({ kind: "message_arrived", text: JSON.stringify(message) })),
  );
}

export function dropped(page: PageHeld): PageStep {
  return pageAfter(page, { kind: "connection_closed", connection: "text" });
}

export const caughtUp = { kind: "caught_up" };

export function saidBy(voice: number | null, ...bubbles: readonly number[]) {
  return { kind: "said_by", voice, bubbles };
}

export function feedOf(conversation: ConversationShown | null): readonly string[] {
  if (conversation === null) {
    throw new Error("The page shows no feed");
  }
  return conversation.feed.map(({ bubble }) => plain(bubble.words));
}

export const noticeOn = (page: PageHeld) => conversationOf(page).notice;

export function invitedOn(page: PageHeld) {
  const shown = pageShown(page);
  return shown.kind === "invited" ? shown.invited : null;
}

export const memberOn = (page: PageHeld): MembershipShown | null =>
  menuShown(page)
    ?.rows.flat()
    .find((row) => row.name === "member")?.membership ?? null;

export const coveredOn = (page: PageHeld) => sessionShown(page).covered;

export function statusOn(page: PageHeld, at = 0): string | null {
  const shown = startUpShown(page, at);
  return shown?.kind === "filling" ? shown.status : null;
}

export const inSeoul = { zone: "Asia/Seoul", momentWritten: clock.momentWritten };

export function endOn(page: PageHeld, read = true): EndedShown["told"] {
  const shown = endedShown(page, inSeoul);
  if (shown === null) {
    throw new Error("The session hasn't ended");
  }
  return read ? shown.told : shown.untilRead;
}

function problemsOn(page: PageHeld): readonly ProblemShown[] {
  const { problems } = sessionShown(page);
  if (problems === null) {
    throw new Error("The page shows no session that could have a problem");
  }
  return problems;
}

export const wrongOn = (page: PageHeld) => problemsOn(page).map(({ kind }) => kind);

export const linesOn = (page: PageHeld) => problemsOn(page).map(({ line }) => line);

export function putRight(page: PageHeld): PageStep {
  const tapped = problemsOn(page).find(({ button }) => button?.tapped)?.button?.tapped;
  if (!tapped) {
    throw new Error("Voicewell offers no button to tap");
  }
  return pageAfter(page, tapped);
}

export const something = expect.stringMatching(/\S/);

export function doneWithBytes(step: PageStep) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

export const aReceipt = {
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
  speech_models: { kind: "speech_models", ctc: "3B", llm: "1B" },
  input_cost: "$0.60",
  output_cost: "$0.23",
} as const;

export type Standing = Omit<AccountShown, "money"> & Omit<Money, "kind">;

export function samsAccount(standing: Partial<Standing> = {}): AccountShown {
  const { credits, refundable, refunded, receipts, buy_offers, buy_terms, ...rest } = standing;
  return {
    kind: "account_shown",
    sign_in: SAMS_SIGN_IN,
    groups: [trial, bookClub],
    voices: [],
    members: [],
    money: {
      kind: "money",
      credits: credits ?? "$5.25",
      refundable: refundable ?? null,
      refunded: refunded ?? null,
      refund_days: 10,
      receipts: receipts ?? [],
      buy_offers: buy_offers ?? [],
      buy_terms: buy_terms ?? "",
    },
    ...rest,
  };
}

export const signedOut = {
  kind: "signed_out",
  signs_in: { kind: "by_google", client_id: "client-1" },
} as const;

export function signedInAsSam(
  standing: Partial<Standing> = {},
  kept: Partial<Kept> = {},
  languages: readonly string[] = ["en-GB"],
): PageStep {
  const { page } = opened(FRONT_DESK, languages, { signIn: SAMS_SIGN_IN, ...kept });
  return pageAfter(page, answered(seeAccount, samsAccount(standing)));
}

export const everyRoomBusy = { kind: "all_rooms_busy", why: "No GPU available." } as const;
