import { expect } from "vitest";
import { accountShown } from "./page/src/core/account";
import { conversationOn, conversationShown } from "./page/src/core/conversation";
import { endedShown } from "./page/src/core/ending";
import type { Answered, AnswerTo, Asked, AskName } from "./page/src/core/front_desk";
import { sealed, type WholePage } from "./page/src/core/held";
import { inviteShown } from "./page/src/core/invitation";
import { pageShown } from "./page/src/core/joining";
import { type Kept, keeping, keptAfter } from "./page/src/core/kept";
import { membershipShown } from "./page/src/core/membership";
import { menuShown } from "./page/src/core/menu";
import type { ConversationPart, PlaceOf } from "./page/src/core/place";
import { problemsShown } from "./page/src/core/problems";
import { sessionShown } from "./page/src/core/session";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { assertShowing } from "./page/src/core/step";
import { type PageStep, pageAfter, pageOpened } from "./page/src/core/whole_page";
import type { AccountShown } from "./page/src/wire/front_desk_asks";
import { clock } from "./page/src/world/clock";

export const frontDesk = "https://voicewell.test/";

export function opened(address: string, languages: readonly string[] = [], kept: Partial<Kept> = {}): PageStep {
  return pageOpened({ address, languages, kept: keptAfter(null, keeping(kept)) });
}

export function asking(asked: Asked, after = 0) {
  return { kind: "ask_front_desk", asked, after };
}

export function answered<Name extends AskName>(asked: Asked<Name>, answer: AnswerTo<Name> | null, at = 0): Answered {
  return { kind: "front_desk_answered", asked, text: answer === null ? null : JSON.stringify(answer), at };
}

export const samsSignIn = "sign-in-mark-1";
export const seeAccount = { kind: "see_account", sign_in: samsSignIn } as const;
export const seeNobodys = { kind: "see_account", sign_in: null } as const;
export const followAsHost = { kind: "follow_start", key: "host-key-1" } as const;
export const followAsGuest = { kind: "follow_start", key: "guest-key-1" } as const;
export const endIt = { kind: "end_or_cancel", host_key: "host-key-1" } as const;
export const seeReceipt = { kind: "see_receipt", host_key: "host-key-1" } as const;

export const trial = { kind: "group", id: 1, name: "Trial" } as const;
export const bookClub = { kind: "group", id: 2, name: "Book club" } as const;

export function samsPage(languages: readonly string[] = ["en-GB"], kept: Partial<Kept> = {}): WholePage {
  return signedInAsSam({}, kept, languages).page;
}

export function hostStarting() {
  return pageAfter(samsPage(), { kind: "start_tapped", key: "host-key-1", at: 0 });
}

export const start = { kind: "start_session", sign_in: samsSignIn, group: 1, host_key: "host-key-1" } as const;

export function startAnswered(page: WholePage, answer: AnswerTo<"start_session"> | null) {
  return pageAfter(page, answered(start, answer));
}

export const yours = (hosting: boolean) =>
  ({ kind: "your_session", hosting, guest_key: "guest-key-1", group_name: "Book club" }) as const;

export function openedAgain(address: string, ...steps: readonly PageStep[]): PageStep {
  const kept = steps
    .flatMap(({ effects }) => effects)
    .reduce<string | null>(
      (soFar, effect) => (effect.kind === "keep" || effect.kind === "forget_key" ? keptAfter(soFar, effect) : soFar),
      keptAfter(null, keeping({ signIn: samsSignIn })),
    );
  return pageOpened({ address, languages: ["en-GB"], kept });
}

export function hostStartingUp() {
  return startAnswered(hostStarting().page, yours(true));
}

export function progressed(page: WholePage, answer: AnswerTo<"follow_start"> | null, at = 0) {
  return pageAfter(
    page,
    answered({ kind: "follow_start", key: "key" in page.place ? page.place.key : "" }, answer, at),
  );
}

export function settingUpFor(stage: "renting" | "setting_up", expected: number, elapsed: number, hosting = true) {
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

export const letIn = { kind: "let_in", audio_key: "audio-key-1" };
export const letInAgain = { kind: "let_in", audio_key: "audio-key-2" };

export function hostInSession() {
  return told(hostJoining().page, [letIn]);
}

export const inviteLink = "https://voicewell.test/#key=guest-key-1";

export function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, guestsWayIn);
}

export function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return told(guestJoining(deviceLanguages).page, [letIn]);
}

export function earlyGuest(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, settingUpFor("renting", 200, 1, false), 1);
}

export function recording(page: WholePage): PageStep {
  return pageAfter(page, { kind: "recorder_started", rate: 48_000, at: 3 });
}

export function guestReading(): PageStep {
  return pageAfter(guestChoosing().page, { kind: "join_tapped", mic: false });
}

export function guestRecording(): WholePage {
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

export function connecting(key: string) {
  return {
    kind: "connect",
    connection: "text",
    address: "wss://session.voicewell.test/phone",
    first: { kind: "arrived", key },
  };
}

export function conversationOf(page: WholePage): ConversationPart {
  const conversation = conversationOn(told(page, [languagesTold([], "joined", "kor_Hang", true)]).page.place);
  if (conversation === null) {
    throw new Error("The page shows no conversation");
  }
  return conversation;
}

export function bubbleOf(id: number, voice: number | null, final: readonly string[], partial: readonly string[] = []) {
  return { kind: "bubble", id, voice, final, partial, heard: [], speaking: false, not_translated: false };
}

export function told(page: WholePage, messages: readonly object[]): PageStep {
  let step: PageStep = { page, effects: [] };
  const effects: PageStep["effects"][number][] = [];
  for (const message of messages) {
    step = pageAfter(step.page, { kind: "message_arrived", text: JSON.stringify(message) });
    effects.push(...step.effects);
  }
  return { page: step.page, effects };
}

export function dropped(page: WholePage): PageStep {
  return pageAfter(page, { kind: "connection_closed", connection: "text" });
}

export function languagesTold(
  spoken: readonly string[],
  change: "joined" | "left" | "changed",
  language: string | null,
  own: boolean,
): object {
  return { kind: "session_languages", spoken, here: 2, change, language, yours: own };
}

export function text(words: readonly string[]): string {
  return words.join(" ");
}

export function feedOf(conversation: ConversationPart | null): string[] {
  if (conversation === null) {
    throw new Error("The page shows no feed");
  }
  return conversationShown(conversation).feed.map((item) =>
    item.kind === "note" ? item.text : text(item.bubble.runs.find(({ kind }) => kind === "final")?.words ?? []),
  );
}

function inSession({ place }: WholePage): PlaceOf<"in_session"> {
  assertShowing(place, "in_session");
  return place;
}

export function atStart({ place }: WholePage): PlaceOf<"start"> {
  assertShowing(place, "start");
  return place;
}

export const startOn = (page: WholePage): ReturnType<typeof startShown> => startShown(sealed(page));
export const startUpOn = (page: WholePage, at: number) => startUpShown(sealed(page), at);
export function invitedOn(page: WholePage) {
  const shown = pageShown(sealed(page));
  return shown.kind === "invited" ? shown.invited : null;
}

export const inviteOn = (page: WholePage): ReturnType<typeof inviteShown> => inviteShown(sealed(page), frontDesk);
export const menuOn = (page: WholePage) => menuShown(sealed(page));
export const accountOn = (page: WholePage) => accountShown(sealed(page));
export const memberOn = (page: WholePage): ReturnType<typeof membershipShown> =>
  page.place.kind === "in_session" ? membershipShown(sealed(page)) : null;

export const coveredOn = (page: WholePage) => sessionShown(sealed(page)).covered;

export function statusOn(page: WholePage, at = 0): string | null {
  const shown = startUpOn(page, at);
  return shown?.kind === "filling" ? shown.status : null;
}

export const inSeoul = { zone: "Asia/Seoul", momentWritten: clock.momentWritten };

export function endOn(page: WholePage, read = true): ReturnType<typeof endedShown> {
  return endedShown(sealed(page), read, inSeoul);
}

export const wrongOn = (page: WholePage) => problemsShown(inSession(page)).map(({ kind }) => kind);

export const micLineOn = (page: WholePage) =>
  problemsShown(inSession(page)).find(({ kind }) => kind === "mic")?.line ?? null;

export function putRight(page: WholePage): PageStep {
  const tapped = problemsShown(inSession(page)).find(({ button }) => button.tapped !== null)?.button.tapped;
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
} as const;

export function samsAccount(standing: Partial<AccountShown> = {}): AccountShown {
  return {
    kind: "account_shown",
    sign_in: samsSignIn,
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
  };
}
export const signedOut = { kind: "signed_out", google_client_id: "client-1" } as const;

export function signedInAsSam(
  standing: Partial<AccountShown> = {},
  kept: Partial<Kept> = {},
  languages: readonly string[] = ["en-GB"],
): PageStep {
  const { page } = opened(frontDesk, languages, { signIn: samsSignIn, ...kept });
  return pageAfter(page, answered(seeAccount, samsAccount(standing)));
}
