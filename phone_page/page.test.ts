// The Phone page, from its core: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { BROWSER_HERE, type PhoneGiven, type ShippedPage, shippedPage } from "./harness/src/harness";
import { accountShown } from "./page/src/core/account";
import { type ConversationPart, conversationOn, feedShown, namingShown } from "./page/src/core/conversation";
import { endedShown } from "./page/src/core/ending";
import type { Answered, AnswerTo, Asked, AskName } from "./page/src/core/front_desk";
import { inviteShown } from "./page/src/core/invitation";
import { invitedShown } from "./page/src/core/joining";
import { type Kept, keeping, keptAfter } from "./page/src/core/kept";
import { membershipShown } from "./page/src/core/membership";
import { type MenuRow, menuShown } from "./page/src/core/menu";
import type { PlaceOf } from "./page/src/core/place";
import { problemsShown } from "./page/src/core/problems";
import { receiptShown } from "./page/src/core/receipt";
import { type AccountRow, groupsShown, type StartOpen, startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { type Happening, type PageStep, pageAfter, pageOpened, type WholePage } from "./page/src/core/whole_page";
import type { AccountShown } from "./page/src/world/front_desk_asks";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The page opened at `address` on a device in `languages`, the browser having kept nothing but `kept`.
function opened(address: string, languages: readonly string[] = [], kept: Partial<Kept> = {}): PageStep {
  return pageOpened({ address, languages, kept: keptAfter(null, keeping(kept)) });
}

// The page asks the Front desk `asked`, in `after` seconds.
function asking(asked: Asked, after = 0) {
  return { kind: "ask_front_desk", asked, after };
}

// The Front desk's `answer` to `asked`, when the page's own clock read `at`; null for none.
function answered<Name extends AskName>(asked: Asked<Name>, answer: AnswerTo<Name> | null, at = 0): Answered {
  return { kind: "front_desk_answered", asked, text: answer === null ? null : JSON.stringify(answer), at };
}

// What Sam's page asks, signed in, and one signed in to no Account.
const samsSignIn = "sign-in-mark-1";
const seeAccount = { kind: "see_account", sign_in: samsSignIn } as const;
const seeNobodys = { kind: "see_account", sign_in: null } as const;
// What the Host's page asks of its session, and a Guest's.
const followAsHost = { kind: "follow_start", key: "host-key-1" } as const;
const followAsGuest = { kind: "follow_start", key: "guest-key-1" } as const;
const endIt = { kind: "end_or_cancel", host_key: "host-key-1" } as const;
const seeReceipt = { kind: "see_receipt", host_key: "host-key-1" } as const;

// The owner's Groups.
const trial = { kind: "group", id: 1, name: "Trial" } as const;
const bookClub = { kind: "group", id: 2, name: "Book club" } as const;

// The page of someone signed in as Sam on a phone in `languages`. It kept nothing but that and `kept`.
function samsPage(languages: readonly string[] = ["en-GB"], kept: Partial<Kept> = {}): WholePage {
  return signedInAsSam({}, kept, languages).page;
}

// The Host's page, after tapping Start session for the trial Group, waiting for the Front desk's answer.
function hostStarting() {
  return pageAfter(samsPage(), { kind: "start_tapped", key: "host-key-1", at: 0 });
}

// The page's ask to start a session, as hostStarting taps it.
const start = { kind: "start_session", sign_in: samsSignIn, group: 1, host_key: "host-key-1" } as const;

// `page`, the Host's page starting a session, given `answer` by the Front desk, or none.
function startAnswered(page: WholePage, answer: AnswerTo<"start_session"> | null) {
  return pageAfter(page, answered(start, answer));
}

// The session as the Front desk tells of it, to its Host's page if `hosting`, else a Guest's.
const yours = (hosting: boolean) =>
  ({ kind: "your_session", hosting, guest_key: "guest-key-1", group_name: "Book club" }) as const;

// The page opened again at `address`, the browser having kept what each of `steps`, in turn, had it keep.
function openedAgain(address: string, ...steps: readonly PageStep[]): PageStep {
  const kept = steps
    .flatMap(({ effects }) => effects)
    .reduce<string | null>(
      (text, effect) => (effect.kind === "keep" || effect.kind === "forget_key" ? keptAfter(text, effect) : text),
      keptAfter(null, keeping({ signIn: samsSignIn })),
    );
  return pageOpened({ address, languages: ["en-GB"], kept });
}

// The Host's page, told by the Front desk its start has begun.
function hostStartingUp() {
  return startAnswered(hostStarting().page, yours(true));
}

// `page` given `answer` to how its start is going, or none, when the page's own clock read `at`.
function progressed(page: WholePage, answer: AnswerTo<"follow_start"> | null, at = 0) {
  return pageAfter(
    page,
    answered({ kind: "follow_start", key: "key" in page.place ? page.place.key : "" }, answer, at),
  );
}

// The Front desk's answer that a start is at `stage`, `elapsed` of the `expected` seconds gone.
function settingUpFor(stage: "renting" | "setting_up", expected: number, elapsed: number, hosting = true) {
  return {
    kind: "on_its_way",
    session: yours(hosting),
    stage,
    expected_seconds: expected,
    elapsed_seconds: elapsed,
  } as const;
}

// The Front desk's answers that the session is ready, to its Host's page and to a Guest's; and that it is over.
const readyFor = (hosting: boolean) =>
  ({ kind: "ready", session: yours(hosting), address: "https://session.voicewell.test" }) as const;
const hostsWayIn = readyFor(true);
const guestsWayIn = readyFor(false);
const isOver = { kind: "session_over", may_join: false } as const;

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return progressed(hostStartingUp().page, hostsWayIn);
}

// The session's message that lets a Phone in; and once more, with another key for its audio.
const letIn = { kind: "let_in", audio_key: "audio-key-1" };
const letInAgain = { kind: "let_in", audio_key: "audio-key-2" };

// The Host's page in the session, told it is ready.
function hostInSession() {
  return told(hostJoining().page, [letIn]);
}

// An Invite link, the Guests' key in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#key=guest-key-1";

// A Guest's page, opened from an Invite link to a running session and sent in, before the session lets it in.
function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, guestsWayIn);
}

// A Guest's page, told the session is ready, on You're invited.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return told(guestJoining(deviceLanguages).page, [letIn]);
}

// An early Guest's page on You're invited, told the session is still starting, on a phone in `deviceLanguages`.
function earlyGuest(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, settingUpFor("renting", 200, 1, false), 1);
}

// `page`, its mic coming on.
function recording(page: WholePage): PageStep {
  return pageAfter(page, { kind: "recorder_started", rate: 48000, at: 3 });
}

// A Guest's page, joined speaking Korean, its mic recording; and that page, its person having turned the mic off.
function guestRecording(): WholePage {
  return recording(pageAfter(guestChoosing().page, { kind: "join_tapped" }).page).page;
}
function readyToRecord() {
  return pageAfter(guestRecording(), { kind: "mic_tapped" });
}

// The Host's page, its mic recording since Join session was tapped.
function hostRecording() {
  return recording(pageAfter(hostInSession().page, { kind: "record_tapped" }).page);
}

// The effect of asking for the mic, its audio to go to the session.
const askingForTheMic = {
  kind: "record",
  connection: "audio",
  within: 15,
  mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  address: "wss://session.voicewell.test/phone/audio",
};

// The effect of telling the session that its reader speaks `language`.
function tellingLanguage(language: string) {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

// The effect of connecting to the session, arriving with `key`, which no address carries.
function connecting(key: string) {
  return {
    kind: "connect",
    connection: "text",
    within: 15,
    address: "wss://session.voicewell.test/phone",
    first: { kind: "arrived", key },
  };
}

// The conversation of the session `page` is in, though it hasn't all come.
function conversationOf(page: WholePage): ConversationPart {
  return inSession(page).conversation;
}

// The session's message sending Bubble `id` of `voice`, its Final words then its Partial words.
function bubbleOf(id: number, voice: number | null, final: readonly string[], partial: readonly string[] = []) {
  return { kind: "bubble", id, voice, final, partial, heard: [], speaking: false, not_translated: false };
}

// `page` told each of `messages` in turn, as the session sends them; the last step, with every effect along the way.
function told(page: WholePage, messages: readonly object[]): PageStep {
  let step: PageStep = { page, effects: [] };
  const effects: PageStep["effects"][number][] = [];
  for (const message of messages) {
    step = pageAfter(step.page, { kind: "message_arrived", text: JSON.stringify(message) });
    effects.push(...step.effects);
  }
  return { page: step.page, effects };
}

// `page`, its connection to the session dropped.
function dropped(page: WholePage): PageStep {
  return pageAfter(page, { kind: "connection_closed", connection: "text" });
}

// The session's message that a Phone, this one if `yours`, made `change` to its languages, speaking `language`.
function languagesTold(
  spoken: readonly string[],
  change: "joined" | "left" | "changed",
  language: string | null,
  yours: boolean,
): object {
  return { kind: "session_languages", spoken, here: 2, change, language, yours };
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
}

// The feed of `conversation`, in order: each Bubble's words and each note.
function feedOf(conversation: ConversationPart | null): string[] {
  expect(conversation).not.toBeNull();
  return feedShown(conversation as ConversationPart).map((item) =>
    item.kind === "note" ? item.text : text(item.bubble.runs.find(({ kind }) => kind === "final")?.words ?? []),
  );
}

// The place `page` shows, failing the test unless it is in a session.
function inSession({ place }: WholePage): PlaceOf<"in_session"> {
  expect(place.kind).toBe("in_session");
  return place as PlaceOf<"in_session">;
}

// The place `page` shows, failing the test unless it is Start.
function atStart({ place }: WholePage): PlaceOf<"start"> {
  expect(place.kind).toBe("start");
  return place as PlaceOf<"start">;
}

// What each part of the page says on `page`: Start; how a start is going when the page's own clock reads `at`; You're
// invited; the Invite link; the Menu; the Account; and Become a Member.
const startOn = (page: WholePage) => startShown(atStart(page), page.signIn);
const startUpOn = ({ place }: WholePage, at: number) => startUpShown(place, at);
const invitedOn = ({ place }: WholePage) => invitedShown(place);
const inviteOn = ({ place }: WholePage) => inviteShown(place, frontDesk);
const menuOn = ({ place }: WholePage) => menuShown(place);
const accountOn = ({ signIn }: WholePage) => accountShown(signIn);
const memberOn = ({ place }: WholePage) => ("membership" in place ? membershipShown(place) : null);

// How the start `page` waits on is going at `at`, in words.
function statusOn(page: WholePage, at = 0): string | null {
  const shown = startUpOn(page, at);
  return shown?.kind === "filling" ? shown.status : null;
}

// What Voicewell says last on `page`, once it has been `read` that a Receipt is being prepared.
function endOn({ place }: WholePage, read = true) {
  expect(place.kind).toBe("session_ended");
  return endedShown(place as PlaceOf<"session_ended">, read);
}

// What Voicewell says is wrong on `page`.
const wrongOn = (page: WholePage) => problemsShown(inSession(page)).map(({ kind }) => kind);

// `page` after a tap on the first button that puts something right.
function putRight(page: WholePage): PageStep {
  const tapped = problemsShown(inSession(page)).find(({ button }) => button.tapped !== null)?.button.tapped;
  if (!tapped) {
    throw new Error("Voicewell offers no button to tap");
  }
  return pageAfter(page, tapped);
}

// Whatever Voicewell says, as opposed to nothing.
const something = expect.any(String);

// What `step` does, each audio frame written out as its bytes.
function doneWithBytes(step: PageStep) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

// One Receipt, as the Front desk sends it.
const aReceipt = {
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

// The Front desk's answers that Sam is signed in, the Account standing as `standing` says; and that no one is.
function samsAccount(standing: Partial<AccountShown> = {}): AccountShown {
  return {
    kind: "account_shown",
    sign_in: samsSignIn,
    groups: [trial, bookClub],
    credits: "$5.25",
    refundable: null,
    refunded: null,
    receipts: [],
    buy_offers: [],
    buy_terms: "",
    ...standing,
  };
}
const signedOut = { kind: "signed_out", google_client_id: "client-1" } as const;

// The page once told it is signed in as Sam, the Account as `standing` says, on a phone in `languages` having kept `kept`.
function signedInAsSam(
  standing: Partial<AccountShown> = {},
  kept: Partial<Kept> = {},
  languages: readonly string[] = ["en-GB"],
): PageStep {
  const { page } = opened(frontDesk, languages, { signIn: samsSignIn, ...kept });
  return pageAfter(page, answered(seeAccount, samsAccount(standing)));
}

// A Guest's phone opening an Invite link to a running session; and Sam's, opening Start to host the trial Group.
const guestsPhone: PhoneGiven = {
  address: "/#key=guest-key-1",
  kept: null,
  storage: "works",
  answers: ({ kind }) => (kind === "see_account" ? signedOut : kind === "follow_start" ? guestsWayIn : null),
  audioOpens: true,
};
const samsPhone: PhoneGiven = {
  ...guestsPhone,
  address: "/",
  kept: keptAfter(null, keeping({ signIn: samsSignIn, lastStart: { group: trial, speaks: "eng_Latn" } })),
  answers: ({ kind }) =>
    ({ see_account: samsAccount(), start_session: yours(true), follow_start: hostsWayIn })[kind as string] ?? null,
};

// A test that `name`, on the shipped page opened in a real browser as `around` says.
function onAPhone(name: string, around: PhoneGiven, then: (phone: ShippedPage) => Promise<void>): void {
  test.skipIf(!BROWSER_HERE)(`in a real browser, ${name}`, { timeout: 60_000 }, async () => {
    const phone = await shippedPage(around);
    try {
      await then(phone);
    } finally {
      await phone.closed();
    }
  });
}
const button = ({ page }: ShippedPage, name: string) => page.getByRole("button", { name, exact: true });
const tapped = (phone: ShippedPage, name: string) => button(phone, name).tap({ timeout: 10_000 });
// The person taps Join session once it is ready, and the session begins to hear them.
async function joined(phone: ShippedPage): Promise<void> {
  await tapped(phone, "Join session");
  await expect.poll(() => phone.recordings().at(-1)?.open).toBe(true);
}
const offers = async (phone: ShippedPage, name: string) => (await button(phone, name).count()) > 0;

describe("Joining a session", () => {
  test("the Host's page is sent in once the session is ready, and one tap on Join session starts the mic", () => {
    const started = hostStarting();
    const begun = hostStartingUp();
    const sentIn = hostJoining();
    const ready = hostInSession();
    const tapped = pageAfter(ready.page, { kind: "record_tapped" });
    const on = recording(tapped.page);

    expect(started.effects).toEqual([
      // Before it asks, so a reload gets back in though no answer came.
      keeping({ key: "host-key-1", lastStart: { group: trial, speaks: "eng_Latn" } }),
      asking(start),
    ]);
    expect(begun.effects).toMatchObject([keeping({ key: "host-key-1" }), asking(followAsHost), { kind: "later" }]);
    expect(sentIn.effects).toEqual([connecting("host-key-1")]);
    // The Host chose My language before starting, so the session is told at once.
    expect(ready.effects).toEqual([tellingLanguage("eng_Latn")]);
    expect(startUpOn(ready.page, 0)).toEqual({ kind: "ready" });
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(on.effects).toMatchObject([{ kind: "tell_session", message: { kind: "tapped_to_record" } }]);
    // Turning the mic off later doesn't bring Join session back.
    expect(startUpOn(on.page, 0)).toBeNull();
    expect(startUpOn(pageAfter(on.page, { kind: "mic_tapped" }).page, 0)).toBeNull();
  });

  test("a Guest sees whose session it is and the phone's language, and joins with one tap", () => {
    const page = opened(inviteLink, ["ko-KR"]);
    const sentIn = guestJoining();
    const invited = guestChoosing().page;
    const open = pageAfter(invited, { kind: "invited_languages_tapped" }).page;
    const changed = pageAfter(open, { kind: "speaks_chosen", language: "eng_Latn" }).page;
    const joined = pageAfter(changed, { kind: "join_tapped" });

    expect(page.effects).toContainEqual(asking(followAsGuest));
    expect(sentIn.effects).toEqual([connecting("guest-key-1")]);
    // Nothing of a start flashes on the way in to a session already running.
    expect([page.page, sentIn.page, invited].map((page) => startUpOn(page, 0))).toEqual([null, null, null]);
    expect(invitedOn(invited)).toEqual({ group: "Book club", speaks: "한국어", choosing: false, problem: null });
    expect(invitedOn(open)).toMatchObject({ choosing: true });
    expect(invitedOn(changed)).toMatchObject({ speaks: "English", choosing: false });
    expect(joined.effects).toEqual([tellingLanguage("eng_Latn"), askingForTheMic]);
    expect(invitedOn(joined.page)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "eng_Latn" }).page;

    expect(invitedOn(page)).toMatchObject({ problem: something });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", problem: null });
  });

  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { key: "host-key-1" };
    const reopened = samsPage(["en-GB"], kept);
    const before = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 50), 50).page;

    const waiting = progressed(reopened, settingUpFor("setting_up", 180, 50), 50).page;
    const over = progressed(reopened, isOver);

    expect(opened(frontDesk, ["en-GB"], kept).effects).toContainEqual(asking(followAsHost));
    expect(startUpOn(waiting, 60)).toEqual(startUpOn(before, 60));
    expect(inviteOn(waiting).link).toBe(inviteLink);
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting("host-key-1")]);
    expect(startOn(over.page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a Guest who joins late sees all that was said before at once", () => {
    const sending = told(readyToRecord().page, [
      languagesTold(["eng_Latn"], "joined", null, true),
      bubbleOf(1, 1, ["좋은"]),
      bubbleOf(2, 2, ["아침"]),
    ]).page;
    const here = told(sending, [languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", true)]).page;

    expect(conversationOn(sending.place)).toBeNull();
    expect(feedOf(conversationOn(here.place)).slice(0, 2)).toEqual(["좋은", "아침"]);
  });

  onAPhone(
    "a Guest who goes on to host from the same tab gets back into their own session on a reload",
    {
      ...samsPhone,
      address: "/#key=guest-key-1",
      answers: (asked) =>
        asked.kind === "become_a_member"
          ? { kind: "became_a_member", group: bookClub }
          : asked.kind === "follow_start" && asked.key === "guest-key-1"
            ? { kind: "session_over", may_join: true }
            : samsPhone.answers(asked),
    },
    async (phone) => {
      await tapped(phone, "Become a Member");
      await tapped(phone, "Go to Start");
      await tapped(phone, "Start session");
      await joined(phone);
      await phone.page.reload();
      await joined(phone);
      expect(phone.recordings()).toHaveLength(2);
    },
  );
});

describe("Losing the connection", () => {
  test("a page whose connection drops says so and gets back in by itself, needing a tap only for the mic", () => {
    const korean = languagesTold(["kor_Hang"], "joined", "kor_Hang", true);
    const shown = told(guestRecording(), [bubbleOf(1, 1, ["좋은"]), korean]).page;

    const away = dropped(shown);
    const notYet = progressed(away.page, settingUpFor("setting_up", 180, 200));
    const sentIn = progressed(notYet.page, guestsWayIn);
    // The way in fails once more.
    const again = progressed(dropped(sentIn.page).page, guestsWayIn);
    const letIn = told(again.page, [letInAgain]);
    const back = told(letIn.page, [bubbleOf(1, 1, ["좋은", "아침"]), bubbleOf(2, 2, ["안녕"]), korean]).page;

    expect(away.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking(followAsGuest, 2),
      expect.objectContaining({ kind: "later" }),
    ]);
    expect(notYet.effects).toEqual([asking(followAsGuest, 2)]);
    for (const { page } of [away, notYet, sentIn, again]) {
      expect(startUpOn(page, 200)).toMatchObject({ kind: "filling", cancellable: false });
      // It says so, as no start does.
      expect(statusOn(page, 200)).toBe(statusOn(away.page, 200));
      expect(statusOn(page, 200)).not.toBe(statusOn(hostStartingUp().page));
    }
    expect(sentIn.effects).toEqual([connecting("guest-key-1")]);
    expect(letIn.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(startUpOn(letIn.page, 200)).toBeNull();
    expect(feedOf(conversationOn(back.place)).slice(0, 2)).toEqual(["좋은 아침", "안녕"]);
    // Its mic was on, so it is offered; one its person had turned off isn't.
    expect(wrongOn(back)).toEqual(["mic"]);
    expect(putRight(back).effects).toEqual([askingForTheMic]);
    const quiet = progressed(dropped(readyToRecord().page).page, guestsWayIn);
    expect(wrongOn(told(quiet.page, [letInAgain]).page)).toEqual([]);
  });

  test("a phone that had yet to join stays on You're invited or gets Join session again", () => {
    const invited = dropped(guestChoosing().page).page;
    const host = progressed(dropped(hostInSession().page).page, hostsWayIn).page;

    expect(invitedOn(invited)).toMatchObject({ group: "Book club" });
    expect(startUpOn(told(host, [letIn]).page, 0)).toEqual({ kind: "ready" });
  });

  test("a session that ended while the phone was away says so, on Start for its Host", () => {
    const hosts = progressed(dropped(hostRecording().page).page, isOver).page;
    const guests = progressed(dropped(guestRecording()).page, isOver).page;

    expect(startOn(hosts).problem).toEqual(something);
    expect(endOn(guests).line).toBe(endOn(told(guestRecording(), [{ kind: "session_ended" }]).page).line);
  });
});

describe("Waiting", () => {
  test("cancelling a start goes back to Start, and stops the start and its billing", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 10), 10).page;

    const cancelled = pageAfter(startingUp, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));

    expect(startUpOn(startingUp, 20)).toMatchObject({ cancellable: true });
    expect(cancelled.effects).toContainEqual(asking(endIt));
    expect(pageAfter(hostJoining().page, { kind: "cancel_tapped" }).effects).toEqual([
      { kind: "let_go", connection: "text" },
      asking(endIt),
    ]);
    // Until it says the start is ending, which another start would join, no other starts.
    expect(startOn(cancelled.page)).toMatchObject({
      problem: something,
      button: { kind: "start", ready: false },
    });
    expect(startOn(confirmed.page)).toMatchObject({
      problem: null,
      button: { kind: "start", ready: true },
    });
  });

  test("a Cancel or End that doesn't reach the Front desk is asked again until it does, so billing stops", () => {
    const cancelled = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" }).page;
    const ended = pageAfter(hostRecording().page, { kind: "end_confirmed" });

    for (const page of [cancelled, ended.page]) {
      const unreached = pageAfter(page, answered(endIt, null));
      expect(unreached).toEqual({ page, effects: [asking(endIt, 2)] });
    }
  });

  test("a Cancel that overtakes its start is asked again once the start is answered, so it never runs unseen", () => {
    const starting = hostStarting().page;
    const cancelled = pageAfter(starting, { kind: "cancel_tapped" });
    // The Front desk hears the Cancel first, and knows of no such start. Another may be made meanwhile.
    const stopped = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));
    const heard = stopped.page;
    const another = pageAfter(heard, { kind: "start_tapped", key: "host-key-2", at: 9 }).page;

    expect(startUpOn(starting, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(cancelled.effects).toEqual([asking(endIt)]);
    expect(startOn(heard)).toMatchObject({ problem: null, button: { ready: true } });
    for (const page of [cancelled.page, heard, another]) {
      // One whose answer is lost may have begun all the same.
      for (const answer of [yours(true), null]) {
        expect(startAnswered(page, answer)).toEqual({ page, effects: [asking(endIt)] });
      }
    }
    // A page opened again meanwhile looks for it too.
    expect(openedAgain(frontDesk, hostStarting(), cancelled, stopped).effects).toContainEqual(asking(followAsHost));
  });

  test("a Host's page opened again in a live session offers no Cancel, which would end it for everyone", () => {
    const reopened = samsPage(["en-GB"], { key: "host-key-1" });
    const live = progressed(reopened, hostsWayIn).page;
    // One still starting when it is opened again goes on as a start.
    const waited = progressed(progressed(reopened, settingUpFor("setting_up", 180, 50), 50).page, hostsWayIn).page;

    expect(startUpOn(live, 60)).toMatchObject({ kind: "filling", cancellable: false });
    expect(startUpOn(waited, 60)).toMatchObject({ kind: "filling", cancellable: true });
  });

  test("a start whose answer is lost is found again, or Start says it never began", () => {
    const lost = startAnswered(hostStarting().page, null);
    const found = progressed(lost.page, settingUpFor("renting", 180, 5), 5).page;
    const never = progressed(lost.page, isOver).page;

    expect(lost.effects).toEqual([asking(followAsHost, 2)]);
    expect(startUpOn(lost.page, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(progressed(lost.page, null)).toEqual(lost);
    expect(startUpOn(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    // It says that the Front desk can't be reached, until it is.
    expect(statusOn(lost.page)).not.toBe(statusOn(found));
    expect(startOn(never)).toMatchObject({ problem: something });
  });

  test("a page opened again before its start was answered gets back to that start, and can cancel it", () => {
    const starting = hostStarting();
    const lost = startAnswered(starting.page, null);
    const reopened = openedAgain(frontDesk, starting, lost);
    const signedIn = pageAfter(reopened.page, answered(seeAccount, samsAccount())).page;
    const found = progressed(signedIn, settingUpFor("renting", 180, 5), 5).page;

    expect(reopened.effects).toContainEqual(asking(followAsHost));
    expect(startUpOn(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    expect(pageAfter(found, { kind: "cancel_tapped" }).effects).toEqual([asking(endIt)]);
    // One that never reached the Front desk leaves Start as it was, ready for another.
    expect(startOn(progressed(signedIn, isOver).page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a session told as failed or over isn't told again as the page is opened again, and one still going is found", () => {
    const starting = hostStarting();
    const begun = startAnswered(starting.page, yours(true));
    const failed = progressed(begun.page, { kind: "start_failed", why: "Starting a session needs $0.14 of Credits." });
    const busy = startAnswered(starting.page, { kind: "all_rooms_busy" });
    const ended = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const receiptCame = pageAfter(ended.page, answered(seeReceipt, aReceipt));
    const joined = startAnswered(starting.page, yours(false));
    const guests = told(progressed(joined.page, guestsWayIn).page, [letIn, { kind: "session_ended" }]);
    // Another tab started a session since.
    const another = pageAfter(samsPage(), { kind: "start_tapped", key: "host-key-2", at: 0 });
    const followed = (...steps: readonly PageStep[]) =>
      openedAgain(frontDesk, starting, ...steps).effects.flatMap((effect) =>
        effect.kind === "ask_front_desk" && effect.asked.kind === "follow_start" ? [effect.asked.key] : [],
      );

    expect(startOn(failed.page).problem).toEqual(something);
    expect(startOn(openedAgain(frontDesk, starting, begun, failed).page).problem).toBeNull();
    expect([followed(begun, failed), followed(busy), followed(joined, guests)]).toEqual([[], [], []]);
    // One its Host ended may go on until its Receipt comes, as the Front desk may not have heard.
    expect([followed(begun, ended), followed(begun, ended, receiptCame)]).toEqual([["host-key-1"], []]);
    expect(followed(begun, another, failed)).toEqual(["host-key-2"]);
  });

  test("how far a start has got never goes back", () => {
    const filledOn = (page: WholePage, at: number) => {
      const shown = startUpOn(page, at);
      return shown?.kind === "filling" ? shown.filled : Number.NaN;
    };
    const tapped = hostStartingUp().page;
    const slower = progressed(tapped, settingUpFor("renting", 600, 1), 60).page;
    const quicker = progressed(slower, settingUpFor("setting_up", 90, 2), 62).page;
    const sentIn = progressed(quicker, hostsWayIn, 64).page;

    // A third of the 180 seconds first expected.
    expect(filledOn(tapped, 60)).toBeCloseTo(1 / 3);
    expect(filledOn(slower, 60)).toBeCloseTo(1 / 3);
    expect(filledOn(quicker, 62)).toBeGreaterThan(filledOn(slower, 62));
    expect(filledOn(sentIn, 64)).toBeGreaterThanOrEqual(filledOn(quicker, 64));
  });
});

describe("Inviting people", () => {
  test("the Host, from the Front desk's first answer on, and a Guest show the same Invite link", () => {
    const guests = readyToRecord().page;
    const over = told(guests, [{ kind: "session_ended" }]).page;

    // Nothing to invite to before the Front desk has answered the start.
    expect(inviteOn(hostStarting().page).link).toBeNull();
    for (const page of [hostStartingUp().page, hostJoining().page, hostInSession().page, guests, over]) {
      // Once over it still stands there, greyed out.
      expect(inviteOn(page)).toMatchObject({ link: inviteLink, over: page === over });
    }
  });

  test("the Host can copy or share the Invite link while the session starts", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("renting", 200, 1)).page;

    const tapped = pageAfter(startingUp, { kind: "copy_link_tapped", link: inviteLink });
    const shared = pageAfter(startingUp, { kind: "share_link_tapped", link: inviteLink });
    const copied = pageAfter(tapped.page, { kind: "link_copied" });
    // Still copied as the session gets ready.
    const settingUp = progressed(copied.page, settingUpFor("setting_up", 200, 10), 10).page;

    expect(tapped.effects).toEqual([{ kind: "copy", text: inviteLink }]);
    expect(shared.effects).toEqual([{ kind: "share", link: inviteLink }]);
    expect(copied.effects).toEqual([{ kind: "later", seconds: 2, happening: { kind: "copied_over" } }]);
    const label = inviteOn(startingUp).copyLabel;
    expect(inviteOn(settingUp).copyLabel).not.toBe(label);
    expect(inviteOn(pageAfter(settingUp, { kind: "copied_over" }).page).copyLabel).toBe(label);
  });
});

describe("An early Guest", () => {
  test("waits as the Host does but can't cancel, then taps once more to start the mic", () => {
    const early = earlyGuest();
    const waiting = pageAfter(early.page, { kind: "join_tapped" });
    const settingUp = progressed(waiting.page, settingUpFor("setting_up", 200, 10, false), 10);
    const sentIn = progressed(settingUp.page, guestsWayIn, 20);
    const ready = told(sentIn.page, [letIn]);
    const tapped = pageAfter(ready.page, { kind: "record_tapped" });

    expect(invitedOn(early.page)).toMatchObject({ group: "Book club", speaks: "한국어", problem: null });
    expect(startUpOn(early.page, 1)).toBeNull();
    // The Front desk is being asked already.
    expect(early.effects).toEqual([asking(followAsGuest, 2)]);
    expect(waiting.effects).toEqual([]);
    const waits = [waiting.page, settingUp.page, sentIn.page];
    for (const page of waits) {
      expect(startUpOn(page, 20)).toMatchObject({ kind: "filling", cancellable: false });
    }
    // Each stage says its own.
    expect(new Set(waits.map((page) => statusOn(page, 20))).size).toBe(3);
    expect(startUpOn(ready.page, 30)).toEqual({ kind: "ready" });
    expect(tapped.effects).toEqual([tellingLanguage("kor_Hang"), askingForTheMic]);
    expect(startUpOn(tapped.page, 30)).toBeNull();
  });

  test("who tapped Start session for a Group already starting one waits at once, and can't cancel it", () => {
    const joined = startAnswered(hostStarting().page, yours(false));

    expect(joined.effects).toContainEqual(keeping({ key: "guest-key-1" }));
    expect(startUpOn(joined.page, 0)).toMatchObject({ kind: "filling", cancellable: false });
  });

  test("whose Host ends the session while it starts, or whose start fails, is told which", () => {
    const early = earlyGuest().page;
    const waiting = pageAfter(early, { kind: "join_tapped" }).page;

    const gone = [early, waiting].map((page) => endOn(progressed(page, isOver).page));
    const failed = endOn(progressed(waiting, { kind: "start_failed", why: "No GPU is free right now." }).page);
    // A link to a session already ended says only that it has ended.
    const late = endOn(progressed(opened(inviteLink, ["ko-KR"]).page, isOver).page);

    for (const end of [...gone, failed, late]) {
      expect(end).toEqual({ line: something, receipt: null, offers: null });
    }
    expect(gone[0]).toEqual(gone[1]);
    expect(new Set([gone[0], failed, late].map((end) => end?.line)).size).toBe(3);
  });
});

describe("Becoming a member", () => {
  // What a Guest's page asks to become a Member, signed in with sign-in-mark-2.
  const join = { kind: "become_a_member", sign_in: "sign-in-mark-2", guest_key: "guest-key-1" } as const;
  const tap = { kind: "become_member_tapped" } as const;
  // `page`, offering Google's button, once its person has signed in with it; and one told first that no one is.
  const signedInWithGoogle = (page: WholePage) =>
    [
      { kind: "google_signed_in", idToken: "id-token-2" } as const,
      answered({ kind: "sign_in", google_id_token: "id-token-2" }, samsAccount({ sign_in: "sign-in-mark-2" })),
    ].reduce((at, happening) => pageAfter(at, happening).page, page);
  const signedIn = (page: WholePage) => signedInWithGoogle(pageAfter(page, answered(seeNobodys, signedOut)).page);
  const became = { kind: "became_a_member", group: bookClub } as const;

  test("a Guest becomes a Member of the session's Group during it, after it, or from a link opened just too late", () => {
    const inIt = signedIn(readyToRecord().page);
    const after = told(inIt, [{ kind: "session_ended" }]).page;
    const tooLate = progressed(signedIn(opened(inviteLink, ["ko-KR"]).page), {
      kind: "session_over",
      may_join: true,
    }).page;

    for (const page of [inIt, after, tooLate]) {
      const tapped = pageAfter(page, tap);
      const joined = pageAfter(tapped.page, answered(join, became)).page;

      expect(memberOn(page)?.kind).toBe("offered");
      expect(tapped.effects).toEqual([asking(join)]);
      expect(memberOn(tapped.page)?.kind).toBe("asking");
      expect(memberOn(joined)).toEqual({ kind: "member", text: expect.stringContaining("Book club") });
    }
    expect(endOn(tooLate)).toEqual({ line: something, receipt: null, offers: "become_a_member" });
    expect(memberOn(hostInSession().page)).toBeNull();
  });

  test("a Guest signed out on another phone may sign in and ask again", () => {
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const out = pageAfter(asked, answered(join, signedOut)).page;

    expect(memberOn(out)?.kind).toBe("offered");
    expect(out.signIn.kind).toBe("signed_out");
    expect(pageAfter(signedInWithGoogle(out), tap).effects).toEqual([asking(join)]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const why = "Only someone in a session, or just after it ends, can join its Group.";
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const refused = pageAfter(asked, answered(join, { kind: "membership_refused", why })).page;
    const again = pageAfter(refused, tap);

    expect(memberOn(refused)).toEqual({ kind: "refused", text: why });
    expect(again.effects).toEqual([asking(join)]);
    expect(memberOn(pageAfter(again.page, answered(join, null)).page)).toEqual({
      kind: "refused",
      text: something,
    });
  });
});

describe("Low Credits", () => {
  test("the Host's page says so while they are low, and Buy Credits opens them", () => {
    const low = told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page;

    expect(wrongOn(low)).toEqual(["credits"]);
    const opened = putRight(low);
    expect(menuOn(opened.page)).toMatchObject({ out: true, open: "credits" });
    // For the balance they then show, asked for as they open but not as they shut.
    expect(opened.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(opened.page, { kind: "menu_row_tapped", row: "credits" }).effects).toEqual([]);
    expect(wrongOn(told(low, [{ kind: "hosts_credits", low: false }]).page)).toEqual([]);
  });
});

describe("Ending a session", () => {
  // The Front desk's answer to the Host's page asking for its ended session's Receipt: `receipt`, or none kept yet.
  const receiptCame = (page: WholePage, receipt: AnswerTo<"see_receipt"> = aReceipt) =>
    pageAfter(page, answered(seeReceipt, receipt));
  const hostsEnded = () => told(hostRecording().page, [{ kind: "session_ended" }]);

  test("the Host ending it is told at once that it is ending, until the Receipt comes", () => {
    const ending = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const slow = pageAfter(ending.page, { kind: "receipt_slow" }).page;

    expect(ending.effects).toEqual([
      // The Front desk is asked too, as the session never hears it on a connection that is dead but not yet closed.
      asking(endIt),
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking(seeReceipt),
      { kind: "later", seconds: 10, happening: { kind: "receipt_slow" } },
    ]);
    const over = receiptCame(slow).page;
    expect(endOn(ending.page).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(slow).receipt).toMatchObject({ stage: "slow" });
    expect(endOn(over).receipt).toMatchObject({ stage: "come", came: aReceipt });
    // It says that the session is ending, then that it is over.
    expect(endOn(slow).line).toBe(endOn(ending.page).line);
    expect(endOn(over).line).not.toBe(endOn(slow).line);
  });

  test("every page lets go of an ended session and keeps its conversation, and only the Host is offered another", () => {
    const heard = [bubbleOf(0, 1, ["good", "morning"]), languagesTold(["eng_Latn"], "joined", "eng_Latn", true)];
    const hosts = told(told(hostRecording().page, heard).page, [{ kind: "session_ended" }]);
    const guests = told(told(guestRecording(), heard).page, [{ kind: "session_ended" }]);

    for (const { page, effects } of [hosts, guests]) {
      expect(effects).toContainEqual({ kind: "let_go", connection: "text" });
      expect(effects).toContainEqual({ kind: "let_go", connection: "audio" });
      expect(feedOf(conversationOn(page.place))).toEqual(["good morning"]);
    }
    expect(endOn(hosts.page)).toMatchObject({ offers: "start_another" });
    expect(endOn(guests.page)).toMatchObject({ offers: "become_a_member" });
  });

  test("the Host's page says the Receipt is being prepared, or is slow, until it comes", () => {
    const over = hostsEnded();
    const notYet = receiptCame(over.page, { kind: "no_receipt_yet" });
    const unreached = pageAfter(notYet.page, answered(seeReceipt, null));
    const slow = pageAfter(unreached.page, { kind: "receipt_slow" }).page;
    const kept = receiptCame(slow);

    expect(over.effects).toContainEqual(asking(seeReceipt));
    // Nearly always there within the second, before that it is being prepared has been read.
    expect(notYet.effects).toEqual([asking(seeReceipt, 0.5)]);
    expect(unreached.effects).toEqual([asking(seeReceipt, 2)]);
    expect(endOn(unreached.page).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(slow).receipt).toMatchObject({ stage: "slow", came: null });
    expect(kept.effects.filter(({ kind }) => kind === "ask_front_desk")).toEqual([]);
    expect(endOn(kept.page).receipt).toMatchObject({ stage: "come", came: aReceipt });
    // One that comes at once waits for that it is being prepared to be read.
    expect(endOn(kept.page, false).receipt).toMatchObject({ came: null });
    const ranOut = receiptCame(over.page, { ...aReceipt, out_of_credits: true }).page;
    expect(endOn(ranOut).receipt).toMatchObject({ stage: "come" });
    expect(endOn(ranOut).receipt?.says).not.toBe(endOn(kept.page).receipt?.says);
  });

  test("Start another session goes to Start, which waits until the last session is known to be over", () => {
    const kept = pageAfter(receiptCame(hostsEnded().page).page, { kind: "start_another_tapped" });
    // Before its Receipt comes, the Front desk may still take the last session for a live one, and a start for the
    // same Group would join it as a Guest.
    const early = pageAfter(hostsEnded().page, { kind: "start_another_tapped" });

    expect(startOn(kept.page)).toMatchObject({ problem: null, button: { ready: true } });
    expect(early.effects).toEqual([asking(endIt)]);
    expect(startOn(early.page)).toMatchObject({
      problem: something,
      button: { ready: false },
    });
    // An answer about its Receipt arriving after asks no more.
    expect(receiptCame(early.page, { kind: "no_receipt_yet" }).effects).toEqual([]);
  });

  test("a Receipt says when the session was in the phone's own time zone", () => {
    expect(receiptShown(aReceipt, "Asia/Seoul")).toMatchObject({
      when: "12/18/2026, 12:00 – 1:16 PM",
      startUp: expect.stringContaining("2 min"),
      session: expect.stringContaining("74 min"),
      tokensIn: "6,000,000",
      tokensOut: "460,000",
    });
    expect(receiptShown({ ...aReceipt, ended_at: "2026-12-18T15:30:00+00:00" }, "Asia/Seoul").when).toBe(
      "12/18/2026, 12:00 PM – 12:30 AM",
    );
  });
});

describe("Start", () => {
  // What the phone kept from the last start: the Book club Group, speaking Korean.
  const lastStart = { group: bookClub, speaks: "kor_Hang" };
  // What a tap on Start session on `page` asks of the Front desk.
  const startedOn = (page: WholePage) =>
    pageAfter(page, { kind: "start_tapped", key: "host-key-2", at: 0 }).effects.find(
      ({ kind }) => kind === "ask_front_desk",
    );
  const startingWith = (group: number) => asking({ ...start, group, host_key: "host-key-2" });
  // Taps on `page` on what opens Start's panel, and on a row of the Account in it.
  const tapped = (page: WholePage, opens: StartOpen) => pageAfter(page, { kind: "panel_tapped", opens });
  const tappedRow = (page: WholePage, row: AccountRow) => pageAfter(page, { kind: "account_row_tapped", row });

  test("a returning Host starts with one tap for the remembered Group and My language", () => {
    const { page } = signedInAsSam({}, { lastStart });

    expect(startOn(page)).toEqual({
      group: { name: "Book club", opens: "groups" },
      speaks: "한국어",
      problem: null,
      button: { kind: "start", ready: true },
    });
    expect(startedOn(page)).toEqual(startingWith(2));
  });

  test("choosing another Group shuts the list and starts the session for it", () => {
    const listed = signedInAsSam({}, { lastStart }).page;
    const open = tapped(listed, "groups");
    const chosen = pageAfter(open.page, { kind: "group_chosen", group: trial }).page;

    expect(open.effects).toEqual([asking(seeAccount)]);
    expect(groupsShown(listed.signIn).groups).toEqual([
      { ...trial, chosen: false },
      { ...bookClub, chosen: true },
    ]);
    expect(atStart(chosen).open).toBeNull();
    expect(startedOn(chosen)).toEqual(startingWith(1));
  });

  test("a Host with no Group makes one, named in any script, and starts the session for it", () => {
    const none = signedInAsSam({ groups: [] }).page;
    const makeIt = { kind: "make_group", sign_in: samsSignIn, name: "독서 모임" } as const;
    const itsGroup = { kind: "group", id: 3, name: "독서 모임" } as const;
    const naming = { kind: "group_named", name: " 독서 모임 " } as const;
    const named = pageAfter(tapped(none, "new_group").page, naming);
    const unreached = pageAfter(named.page, answered(makeIt, null)).page;
    const made = pageAfter(named.page, answered(makeIt, { kind: "group_made", group: itsGroup })).page;

    expect(startOn(none)).toMatchObject({
      group: { opens: "new_group" },
      problem: something,
      button: { kind: "start", ready: false },
    });
    expect(pageAfter(none, { kind: "group_named", name: "   " }).effects).toEqual([]);
    expect(named.effects).toEqual([asking(makeIt)]);
    expect(groupsShown(named.page.signIn).making).toBe(true);
    expect(pageAfter(named.page, naming).effects).toEqual([]);
    expect(startOn(unreached).problem).toEqual(something);
    expect(atStart(unreached).open).toBe("new_group");
    expect(pageAfter(unreached, naming).effects).toHaveLength(1);
    expect(startOn(made)).toMatchObject({ group: { name: "독서 모임" }, problem: null });
    expect(atStart(made).open).toBeNull();
    expect(startedOn(made)).toEqual(startingWith(3));
  });

  test("a remembered Group the Account no longer has gives way to its first", () => {
    const gone = { lastStart: { group: { kind: "group", id: 9, name: "Gone" }, speaks: "eng_Latn" } } as const;
    const { page } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn, ...gone });
    const listed = signedInAsSam({}, gone).page;

    expect(startOn(page)).toMatchObject({ group: { name: "Gone" } });
    expect(startOn(listed)).toMatchObject({ group: { name: "Trial" }, problem: null });
  });

  test("Start's panel opens on one thing at a time, and shuts when that is tapped again or chosen in", () => {
    const page = samsPage();
    const groups = tapped(page, "groups").page;
    const languages = tapped(groups, "languages").page;
    const account = tapped(page, "account").page;
    const refund = tappedRow(tappedRow(account, "credits").page, "refund").page;
    const made = answered(
      { kind: "make_group", sign_in: samsSignIn, name: "Choir" },
      { kind: "group_made", group: { kind: "group", id: 3, name: "Choir" } },
    );

    expect([page, groups, languages].map((each) => atStart(each).open)).toEqual([null, "groups", "languages"]);
    expect(atStart(tapped(groups, "groups").page).open).toBeNull();
    expect(atStart(pageAfter(languages, { kind: "speaks_chosen", language: "kor_Hang" }).page)).toMatchObject({
      speaks: "kor_Hang",
      open: null,
    });
    // A Group made meanwhile shuts nothing else.
    expect(atStart(pageAfter(account, made).page).open).toBe("account");
    expect(atStart(refund)).toMatchObject({ open: "account", row: "refund" });
    expect(atStart(tappedRow(refund, "refund").page)).toMatchObject({ open: "account", row: null });
    expect(atStart(pageAfter(refund, { kind: "sign_out_tapped" }).page).open).toBeNull();
  });

  test("the Account opens on what it holds now, not when the page opened", () => {
    const account = tapped(samsPage(), "account");
    const spent = pageAfter(account.page, answered(seeAccount, samsAccount({ credits: "$1.10" }))).page;

    expect(account.effects).toEqual([asking(seeAccount)]);
    expect(accountOn(spent)?.credits).toBe("$1.10");
  });

  test("why a session couldn't start shows on Start until the next start or signing out", () => {
    // Known only once the Front desk looks for a GPU, seconds after it answered the tap.
    const renting = progressed(hostStartingUp().page, settingUpFor("renting", 180, 3), 3).page;
    const noCredits = "Starting a session needs $0.14 of Credits. You have $0.00.";
    const noGpu = "No GPU is free right now.";
    const steps = [
      [progressed(renting, { kind: "start_failed", why: noCredits }), noCredits],
      [progressed(renting, { kind: "start_failed", why: noGpu }), noGpu],
      [startAnswered(hostStarting().page, { kind: "all_rooms_busy" }), something],
    ] as const;

    for (const [{ page }, problem] of steps) {
      expect(startOn(page)).toMatchObject({ problem, button: { ready: true } });
      expect(startedOn(page)).toEqual(startingWith(1));
      // So whoever signs in next isn't told it.
      expect(startOn(pageAfter(page, { kind: "sign_out_tapped" }).page).problem).toBeNull();
    }
  });

  test("Start with no language chosen says to choose one, and can't start until then", () => {
    const page = samsPage(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "kor_Hang" }).page;

    expect(startOn(page)).toMatchObject({ problem: something, button: { kind: "start", ready: false } });
    expect(startOn(chosen)).toMatchObject({
      problem: null,
      speaks: "한국어",
      button: { kind: "start", ready: true },
    });
  });
});

describe("Signing in", () => {
  // The page that opened keeping no sign-in mark, told it is signed out.
  const offeredGoogle = () => pageAfter(opened(frontDesk, ["en-GB"]).page, answered(seeNobodys, signedOut));

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = opened(frontDesk, ["en-GB"]);

    expect(opening.effects).toContainEqual(asking(seeNobodys));
    expect(accountOn(opening.page)).toBeNull();
    expect(startOn(opening.page)).toMatchObject({ group: null, button: { kind: "start", ready: false } });
    expect(offeredGoogle().effects).toEqual([keeping({ signIn: null })]);
    expect(startOn(offeredGoogle().page)).toEqual({
      group: null,
      speaks: "English",
      problem: null,
      button: { kind: "google", clientId: "client-1" },
    });
  });

  test("signing in with Google shows the Account, and lasts after a reload", () => {
    const token = { kind: "sign_in", google_id_token: "id-token-1" } as const;
    const google = pageAfter(offeredGoogle().page, { kind: "google_signed_in", idToken: "id-token-1" });
    const signedIn = pageAfter(google.page, answered(token, samsAccount({ receipts: [aReceipt] })));

    expect(google.effects).toContainEqual(asking(token));
    expect(signedIn.effects).toEqual([keeping({ signIn: samsSignIn })]);
    expect(opened(frontDesk, [], { signIn: samsSignIn }).effects).toContainEqual(asking(seeAccount));
    for (const { page } of [signedIn, signedInAsSam({ receipts: [aReceipt] })]) {
      expect(accountOn(page)).toMatchObject({ credits: "$5.25", receipts: [aReceipt] });
    }
  });

  test("signing out takes effect at once, whatever the Front desk answers", () => {
    const signOut = { kind: "sign_out", sign_in: samsSignIn } as const;
    const out = pageAfter(samsPage(), { kind: "sign_out_tapped" });
    const signedOutPage = pageAfter(out.page, answered(seeNobodys, signedOut)).page;

    expect(out.effects).toMatchObject([
      keeping({ signIn: null }),
      asking(signOut),
      // Whether it is signed in is asked with no sign-in at all.
      asking(seeNobodys),
      { kind: "later" },
    ]);
    expect(startOn(signedOutPage).button).toEqual({ kind: "google", clientId: "client-1" });
    // Nothing the Front desk still says of the old sign-in changes anything.
    for (const page of [out.page, signedOutPage]) {
      const buy = { kind: "buy", sign_in: samsSignIn, offer: 1 } as const;
      for (const late of [answered(signOut, null), answered(seeAccount, samsAccount()), answered(buy, null)]) {
        expect(pageAfter(page, late)).toEqual({ page, effects: [] });
      }
    }
  });

  test("a page signed out on another phone offers to sign in again, wherever it finds out", () => {
    const start = samsPage();
    const tapped = (happening: Happening) => pageAfter(start, happening);
    const signInAgain = { kind: "google", clientId: "client-1" };
    const asks = [
      [tapped({ kind: "panel_tapped", opens: "account" }), seeAccount],
      [tapped({ kind: "group_named", name: "Choir" }), { kind: "make_group", sign_in: samsSignIn, name: "Choir" }],
      [tapped({ kind: "refund_tapped" }), { kind: "refund", sign_in: samsSignIn }],
      [tapped({ kind: "buy_tapped", offer: 0 }), { kind: "buy", sign_in: samsSignIn, offer: 0 }],
      [hostStarting(), { kind: "start_session", sign_in: samsSignIn, group: 1, host_key: "host-key-1" }],
    ] as const;

    for (const [{ page, effects }, asked] of asks) {
      expect(effects).toContainEqual(asking(asked));
      const out = pageAfter(page, answered(asked, signedOut));
      // The tab opened for Stripe is closed, as nothing will come to it.
      const closed = asked.kind === "buy" ? [{ kind: "close_checkout" }] : [];
      expect(out.effects).toEqual(expect.arrayContaining([keeping({ signIn: null }), ...closed]));
      // Its panel shut, nothing said of the last person's asks.
      expect(startOn(out.page)).toEqual({ group: null, speaks: "English", problem: null, button: signInAgain });
      expect(atStart(out.page).open).toBeNull();
    }
  });

  test("a page signed out on another phone during its session stays in it, and only its Account goes", () => {
    const credits = pageAfter(told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page, {
      kind: "buy_credits_tapped",
    });
    const hosts = pageAfter(credits.page, answered(seeAccount, signedOut)).page;

    expect(credits.effects).toContainEqual(asking(seeAccount));
    expect(accountOn(hosts)).toBeNull();
    expect(menuOn(hosts)).toMatchObject({ micOn: true });
    // The Host key, not the sign-in, ends it.
    expect(pageAfter(hosts, { kind: "end_confirmed" }).effects).toContainEqual(asking(endIt));
  });

  test("back at Start with its last session over, the page asks for its Account, whose Credits have changed", () => {
    const over = told(hostRecording().page, [{ kind: "session_ended" }]).page;
    const kept = pageAfter(over, answered(seeReceipt, aReceipt)).page;
    const guests = told(guestRecording(), [{ kind: "session_ended" }]).page;
    const cancelled = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));
    const another = { kind: "start_another_tapped" } as const;

    expect(pageAfter(kept, another).effects).toEqual([asking(seeAccount)]);
    // Its page isn't signed in.
    expect(pageAfter(guests, another).effects).toEqual([{ kind: "leave_invite" }]);
    // Its bill is still open until the Front desk says the start is ending.
    expect(cancelled.effects).toEqual([asking(endIt)]);
    expect(confirmed.effects).toEqual([asking(seeAccount)]);
    // Receipts not reached stay as last shown.
    expect(pageAfter(confirmed.page, answered(seeAccount, null))).toEqual({ page: confirmed.page, effects: [] });
  });
});

describe("Recording", () => {
  test("a phone that refuses the mic offers a button that asks for it again", () => {
    const joining = pageAfter(hostInSession().page, { kind: "record_tapped" }).page;
    const refused = pageAfter(joining, { kind: "recorder_failed" }).page;
    const tapped = putRight(refused);

    expect(wrongOn(refused)).toEqual(["mic"]);
    expect(menuOn(refused)?.micOn).toBe(false);
    expect(startUpOn(refused, 0)).toBeNull();
    expect(tapped.effects).toMatchObject([{ kind: "record" }]);
    expect(wrongOn(recording(tapped.page).page)).toEqual([]);
  });

  test("a phone that stops the mic, as for a call, ends the Recording and says so, and a tap starts a new one", () => {
    const stopped = pageAfter(hostRecording().page, { kind: "recorder_stopped" });
    const tapped = putRight(stopped.page);
    const again = pageAfter(tapped.page, { kind: "recorder_started", rate: 48000, at: 90 });

    // Closing its connection ends it, so words after the call aren't placed as if there had been none.
    expect(stopped.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(wrongOn(stopped.page)).toEqual(["mic"]);
    expect(menuOn(stopped.page)?.micOn).toBe(false);
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(again.effects).toMatchObject([{ message: { kind: "tapped_to_record", audio_key: "audio-key-1", at: 90 } }]);
    expect([wrongOn(again.page), menuOn(again.page)?.micOn]).toEqual([[], true]);
  });

  onAPhone("only a mic the phone stops ends the Recording, not a muted one", guestsPhone, async (phone) => {
    const last = () => phone.recordings().at(-1);
    const heardOn = async () => {
      const before = last()?.heard ?? 0;
      await expect.poll(() => last()?.heard ?? 0, { timeout: 10_000 }).toBeGreaterThan(before);
    };
    await joined(phone);
    await heardOn();
    await phone.phoneDoes("mutes");
    await heardOn();
    expect(await offers(phone, "Turn on mic")).toBe(false);
    for (const what of ["pauses audio", "ends track"] as const) {
      await phone.phoneDoes(what);
      await expect.poll(() => offers(phone, "Turn on mic")).toBe(true);
      await expect.poll(() => last()?.open).toBe(false);
      await tapped(phone, "Turn on mic");
      await heardOn();
    }
    expect(phone.recordings().map(({ open }) => open)).toEqual([false, false, true]);
  });

  onAPhone(
    "a mic whose connection never opens is let go of in 15 seconds, or at once as the session ends",
    { ...guestsPhone, audioOpens: false },
    async (phone) => {
      const opening = async (times: number) => {
        await expect.poll(() => phone.recordings().length, { timeout: 10_000 }).toBe(times);
        expect(await phone.micOn()).toBe(true);
      };
      await tapped(phone, "Join session");
      await opening(1);
      await phone.page.clock.fastForward(15_000);
      await expect.poll(phone.micOn).toBe(false);
      await tapped(phone, "Turn on mic");
      await opening(2);
      phone.sessionEnds();
      await expect.poll(phone.micOn).toBe(false);
    },
  );

  test("a tap on Mic records on this phone, and another lets go of the mic", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });
    const off = pageAfter(recording(tapped.page).page, { kind: "mic_tapped" });

    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    // The Menu shows it on from the tap that turns it on.
    expect([tapped.page, off.page].map((page) => menuOn(page)?.micOn)).toEqual([true, false]);
  });

  test("the session is told the Phone's rate and clock first, then hears each stretch", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "record_tapped" });

    const started = pageAfter(tapped.page, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = pageAfter(started.page, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = pageAfter(first.page, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

    expect(started.effects).toEqual([
      {
        kind: "tell_session",
        connection: "audio",
        message: { kind: "tapped_to_record", audio_key: "audio-key-1", rate: 44100, at: 12.5, name: null },
      },
    ]);
    // Each frame: each sample in 2 bytes, little-endian; 0.5 of full scale is
    // 16384 (0x4000), -0.25 is -8192 (0xE000), and 0.25 is 8192 (0x2000).
    expect(doneWithBytes(first)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0x00, 0x40, 0x00, 0x00, 0x00, 0xe0] },
    ]);
    expect(doneWithBytes(second)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0x00, 0x00, 0x00, 0x20] },
    ]);
  });
});

describe("Showing Bubbles", () => {
  test("a Bubble sent again is replaced in place, and goes when it ends", () => {
    const two = told(readyToRecord().page, [bubbleOf(0, null, ["좋은"]), bubbleOf(1, 2, ["네"])]).page;
    const grown = told(two, [bubbleOf(0, 1, ["좋은", "아침입니다"])]).page;
    const ended = told(grown, [{ kind: "bubble_gone", id: 0 }]).page;

    expect(feedOf(conversationOf(grown))).toEqual(["좋은 아침입니다", "네"]);
    expect(feedOf(conversationOf(ended))).toEqual(["네"]);
  });

  test("a correction joins two Bubbles into one, losing no word, and marks for a moment what it changed", () => {
    const two = told(readyToRecord().page, [bubbleOf(0, 1, ["좋은"]), bubbleOf(1, 2, ["아침"])]).page;
    const joined = told(two, [{ kind: "corrected", bubbles: [bubbleOf(0, 1, ["좋은", "아침"])], gone: [1] }]);
    const later = joined.effects.flatMap((effect) => (effect.kind === "later" ? [effect.happening] : []));
    const after = later.reduce((page, happening) => pageAfter(page, happening).page, joined.page);
    // Which of the words shown, by their place, are marked.
    const marked = (page: WholePage) =>
      feedShown(conversationOf(page)).map((item) => item.kind === "bubble" && item.bubble.runs[0]?.corrected);

    expect(feedOf(conversationOf(joined.page))).toEqual(["좋은 아침"]);
    expect([marked(joined.page), marked(after)]).toEqual([[[1]], [[]]]);
  });

  test("the Host's feed says the Group's Voices couldn't be loaded", () => {
    expect(feedOf(conversationOf(told(hostInSession().page, [{ kind: "voices_not_read" }]).page))).toEqual([something]);
  });

  test("the feed says who changed the languages spoken, and what that changes in the translation", () => {
    const { page } = told(hostRecording().page, [
      languagesTold(["eng_Latn"], "joined", "eng_Latn", true),
      languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", false),
      languagesTold(["kor_Hang", "khm_Khmr"], "changed", "khm_Khmr", true),
      // Voicewell doesn't hear Español, so it isn't said to be translated.
      languagesTold(["khm_Khmr"], "changed", "spa_Latn", false),
      languagesTold([], "left", "khm_Khmr", false),
    ]);

    // Each note's names of languages, in order, then how many things it says.
    const languages = ["한국어", "ខ្មែរ", "English", "Español"];
    const notes = feedOf(conversationOf(page)).map((note) => [
      ...languages.filter((name) => note.includes(name)).sort((one, other) => note.indexOf(one) - note.indexOf(other)),
      note.split(". ").length,
    ]);
    expect(notes).toEqual([
      ["한국어", 2],
      ["ខ្មែរ", "English", 3],
      ["Español", "한국어", 2],
      ["ខ្មែរ", 1],
    ]);
  });

  test("a Bubble in a language no Phone speaks is marked not translated, and no other is", () => {
    const { page } = told(readyToRecord().page, [
      { ...bubbleOf(0, 1, ["bonjour"]), not_translated: true },
      bubbleOf(1, 1, ["안녕하세요"]),
    ]);

    const feed = feedShown(conversationOf(page));
    expect(feed).toMatchObject([{ bubble: { notTranslated: something } }, { bubble: { notTranslated: null } }]);
  });
});

describe("The Menu", () => {
  // `page` once the Menu is pulled out, then each of `rows` tapped.
  const pulledOut = (page: WholePage, ...rows: readonly MenuRow[]) =>
    rows.reduce<WholePage>(
      (at, row) => pageAfter(at, { kind: "menu_row_tapped", row }).page,
      pageAfter(page, { kind: "menu_pulled", out: true }).page,
    );

  test("offers the Host and a Guest what each may do, under the Group's name and how many are here", () => {
    const here = told(hostRecording().page, [languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", false)]);

    expect(menuOn(here.page)).toEqual({
      out: false,
      group: "Book club",
      status: expect.stringContaining("2"),
      speaks: "English",
      micOn: true,
      rows: ["language", "mic", "invite", "credits", "end"],
      open: null,
    });
    expect(menuOn(guestRecording())?.rows).toEqual(["language", "mic", "invite", "member"]);
  });

  test("only a session that has been joined has one, until it ends", () => {
    const out = pulledOut(hostRecording().page);
    const over = told(out, [{ kind: "session_ended" }]).page;

    // The Host's page still to tap Join session; and You're invited.
    expect(menuOn(hostInSession().page)).toBeNull();
    expect(menuOn(guestChoosing().page)).toBeNull();
    // The session may end just as its Menu is tapped.
    expect(menuOn(over)).toBeNull();
    expect(pageAfter(over, { kind: "menu_pulled", out: false })).toEqual({ page: over, effects: [] });
  });

  test("a row opens in place of the last, and shuts when tapped again or a language is chosen in it", () => {
    const host = hostRecording().page;
    const chosen = pageAfter(pulledOut(host, "language"), { kind: "speaks_chosen", language: "kor_Hang" });

    expect(menuOn(pulledOut(host, "credits", "end"))).toMatchObject({ out: true, open: "end" });
    expect(menuOn(pulledOut(host, "end", "end"))?.open).toBeNull();
    expect(menuOn(chosen.page)).toMatchObject({ out: true, open: null, speaks: "한국어" });
    expect(chosen.effects).toEqual([tellingLanguage("kor_Hang")]);
  });
});

describe("Naming a voice", () => {
  // A Guest's page showing a Bubble of Voice 2, numbered 4, and a Bubble with no voice yet, numbered 5.
  const showingVoice2 = () =>
    told(readyToRecord().page, [bubbleOf(4, 2, ["네"], ["좋아요"]), bubbleOf(5, null, ["음"])]).page;
  // That page once the circle beside Voice 2's Bubble is tapped.
  const naming = () => pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 4 }).page;
  // The naming card on `page`: what the Voice said and the name it has; null while it is shut.
  function cardOn(page: WholePage) {
    const card = namingShown(page.place);
    return card === null ? null : { said: card.said, name: card.name };
  }

  test("a Voice's circle opens a card on what it said, and Save tells the session its name", () => {
    const saved = pageAfter(naming(), { kind: "name_saved", name: " Mina " });
    const named = told(saved.page, [{ kind: "voice_named", voice: 2, name: "Mina" }]).page;

    expect(cardOn(naming())).toEqual({ said: "네 좋아요", name: "" });
    expect(cardOn(saved.page)).toBeNull();
    expect(saved.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 2, name: "Mina" } },
    ]);
    expect(feedShown(conversationOf(named))[0]).toMatchObject({ bubble: { voice: { name: "Mina" } } });
    expect(cardOn(pageAfter(named, { kind: "circle_tapped", bubble: 4 }).page)?.name).toBe("Mina");
    // A Bubble with no voice yet has no one to name.
    expect(cardOn(pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 5 }).page)).toBeNull();
  });

  test("shutting the card, saving a blank name or the session ending names no one", () => {
    for (const happening of [{ kind: "naming_shut" }, { kind: "name_saved", name: "  " }] as const) {
      const shut = pageAfter(naming(), happening);
      expect([cardOn(shut.page), shut.effects]).toEqual([null, []]);
    }
    expect(cardOn(told(naming(), [{ kind: "session_ended" }]).page)).toBeNull();
  });
});

describe("Buying Credits", () => {
  const buy_offers = [
    { kind: "buy_offer", pays: "$5", gets: "$4.10" },
    { kind: "buy_offer", pays: "$10", gets: "$8.47" },
  ] as const;
  const buy_terms = "Stripe takes its fee, then Voicewell takes 10%.";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;
  const buy = (offer: number) => ({ kind: "buy", sign_in: samsSignIn, offer }) as const;
  const tapped = pageAfter(buying, { kind: "buy_tapped", offer: 1 });

  test("each amount shows what it gets and what is taken from it, and opens Stripe's Checkout page", () => {
    const address = "https://checkout.stripe.test/1";
    const checkout = pageAfter(tapped.page, answered(buy(1), { kind: "checkout_opened", address }));

    expect(accountOn(buying)).toMatchObject({
      buys: [
        { kind: "buy_offer", pays: "$5", gets: "$4.10" },
        { kind: "buy_offer", pays: "$10", gets: "$8.47" },
      ],
      buyLine: expect.stringContaining(buy_terms),
      buyNote: null,
    });
    expect(tapped.effects).toEqual([asking(buy(1))]);
    expect(checkout.effects).toEqual([{ kind: "open_checkout", address }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = pageAfter(tapped.page, answered(buy(1), null));

    expect(unreached.effects).toEqual([{ kind: "close_checkout" }]);
    expect(accountOn(unreached.page)).toMatchObject({ buyNote: something });
    expect(pageAfter(unreached.page, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
  });
});

// The Front desk's answer that Sam is signed in, holding $8.47 of bought Credits, the Account standing as `standing` says.
function accountOfSam(standing: Partial<AccountShown>) {
  return answered(seeAccount, samsAccount({ credits: "$13.47", refundable: "$8.47", ...standing }));
}

// The page after each of `happenings` in turn, signed in to Sam's Account, holding $8.47 of bought Credits.
function onAccount(...happenings: readonly Happening[]): PageStep {
  return [accountOfSam({}), ...happenings].reduce(
    (step, happening) => pageAfter(step.page, happening),
    opened(frontDesk, [], { signIn: samsSignIn }),
  );
}

// What Sam's page asks for a refund and to delete the Account; and the answer while it hosts.
const refund = { kind: "refund", sign_in: samsSignIn } as const;
const deletion = { kind: "delete_account", sign_in: samsSignIn } as const;
const whileHosting = { kind: "end_session_first" } as const;

describe("Refunds", () => {
  const tap = { kind: "refund_tapped" } as const;
  const askingTheAccount = asking(seeAccount);
  const once = samsAccount({ credits: "$5.00", refundable: null, refunded: "$8.47" });
  const refunded = answered(seeAccount, once);
  const refundAfter = (...happenings: readonly Happening[]) => accountOn(onAccount(...happenings).page)?.refund;

  test("Refund says what goes back to the card, then that it has, with the Credits left", () => {
    const made = onAccount(tap, answered(refund, once));
    const theAmount = expect.stringContaining("$8.47");

    expect(refundAfter()).toEqual({ line: theAmount, note: null, button: { says: theAmount, ready: true } });
    expect(onAccount(tap).effects).toEqual([asking(refund)]);
    expect(refundAfter(tap)).toMatchObject({ note: something, button: { ready: false } });
    expect(accountOn(made.page)).toMatchObject({
      credits: "$5.00",
      refund: { line: expect.not.stringContaining("$"), note: theAmount, button: null },
    });
  });

  test("a refund is refused while hosting, saying why until the Account is opened again", () => {
    const refused = answered(refund, whileHosting);

    expect(refundAfter(tap, refused)).toMatchObject({ note: something, button: { ready: true } });
    expect(refundAfter(tap, refused)?.note).not.toBe(refundAfter(tap, answered(refund, null))?.note);
    expect(refundAfter(tap, refused, { kind: "panel_tapped", opens: "account" })).toEqual(refundAfter());
  });

  test("a refund with no answer says so and may be tapped again, unless the Account says it was made", () => {
    const lost = answered(refund, null);

    expect(onAccount(tap, lost).effects).toEqual([askingTheAccount]);
    expect(refundAfter(tap, lost, accountOfSam({}))).toMatchObject({ note: something, button: { ready: true } });
    expect(refundAfter(tap, lost, refunded)).toEqual(refundAfter(refunded));
  });
});

describe("Deleting an Account", () => {
  const tap = { kind: "delete_account_tapped" } as const;
  const deletionAfter = (...happenings: readonly Happening[]) => accountOn(onAccount(...happenings).page)?.deletion;

  test("deleting the Account forgets the sign-in and offers Google's button again", () => {
    const deleted = onAccount({ kind: "panel_tapped", opens: "account" }, tap, answered(deletion, signedOut));

    expect(onAccount(tap).effects).toEqual([asking(deletion)]);
    expect(deletionAfter(tap)).toEqual({ note: something, ready: false });
    expect(deleted.effects).toEqual([keeping({ signIn: null })]);
    expect(startOn(deleted.page).button).toEqual({ kind: "google", clientId: "client-1" });
    expect(atStart(deleted.page).open).toBeNull();
  });

  test("an Account that couldn't be deleted says why, and may be deleted again", () => {
    const refused = deletionAfter(tap, answered(deletion, whileHosting));
    const unreached = deletionAfter(tap, answered(deletion, null), accountOfSam({}));

    expect([refused, unreached]).toEqual([
      { note: something, ready: true },
      { note: something, ready: true },
    ]);
    expect(refused?.note).not.toBe(unreached?.note);
  });
});

describe("A browser that keeps nothing", () => {
  onAPhone(
    "a Guest gets into the session though the page is refused its storage",
    { ...guestsPhone, storage: "refused" },
    joined,
  );

  onAPhone(
    "a Host starts a session though the page's storage is full",
    { ...samsPhone, storage: "full" },
    async (phone) => {
      await tapped(phone, "Start session");
      await joined(phone);
    },
  );
});

describe("The Front desk out of reach", () => {
  test("a page opening says so once the Front desk has been silent for 3 seconds, until it answers", () => {
    const { page, effects } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn });
    const unanswered = { kind: "sign_in_unanswered" } as const;
    const silent = pageAfter(page, unanswered).page;
    const answers = pageAfter(silent, answered(seeAccount, signedOut)).page;

    expect(effects).toContainEqual({ kind: "later", seconds: 3, happening: unanswered });
    // Meanwhile Start shows what the phone keeps, its button not yet to be tapped.
    const button = { kind: "start", ready: false };
    expect(startOn(page)).toEqual({
      group: { name: something, opens: null },
      speaks: "English",
      problem: null,
      button,
    });
    expect(startOn(silent)).toMatchObject({ problem: something, button });
    expect(startOn(answers)).toMatchObject({ problem: null, button: { kind: "google" } });
  });

  test("an ask that gets no answer, or one that can't be read, is made again 2 seconds later", () => {
    const { page } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn, key: "host-key-1" });

    for (const text of [null, "<html>Bad Gateway</html>"]) {
      expect(pageAfter(page, { ...answered(seeAccount, null), text }).effects).toEqual([asking(seeAccount, 2)]);
      expect(pageAfter(page, { ...answered(followAsHost, null), text }).effects).toEqual([asking(followAsHost, 2)]);
    }
  });
});
