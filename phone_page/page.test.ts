// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { accountShown } from "./page/src/pure_piece/account";
import { type ConversationPart, conversationOn, feedShown, namingShown } from "./page/src/pure_piece/conversation";
import { endedShown } from "./page/src/pure_piece/ending";
import type { Answered, Answers } from "./page/src/pure_piece/front_desk";
import { inviteShown } from "./page/src/pure_piece/invitation";
import { invitedShown } from "./page/src/pure_piece/joining";
import { membershipShown } from "./page/src/pure_piece/membership";
import { menuShown } from "./page/src/pure_piece/menu";
import type { AccountRow, MenuRow, PlaceOf, StartOpen } from "./page/src/pure_piece/place";
import { problemsShown } from "./page/src/pure_piece/problems";
import { receiptShown } from "./page/src/pure_piece/receipt";
import { groupsShown, startShown } from "./page/src/pure_piece/start";
import { startUpShown } from "./page/src/pure_piece/start_up";
import {
  type Happening,
  type PageOpening,
  type PageStep,
  pageAfter,
  pageOpened,
  type WholePage,
} from "./page/src/pure_piece/whole_page";
import type { SignedIn } from "./page/src/world/phone_link";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The page opened at `address` on a device in `languages`, having kept nothing but `kept`.
function opened(address: string, languages: readonly string[] = [], kept: Partial<PageOpening> = {}): PageStep {
  return pageOpened({ address, languages, keptMark: null, keptStart: null, keptSignIn: null, ...kept });
}

// The ask `ask` the page makes of the Front desk with `headers`, in `after` seconds.
function asking(ask: keyof Answers, headers: Readonly<Record<string, string>>, after = 0) {
  return { kind: "ask_front_desk", ask, headers, after };
}

// The Front desk's `answer` to `ask`, made with `headers`, when the page's own clock read `at`; null for none.
function answered<Name extends keyof Answers>(
  ask: Name,
  answer: Answers[Name] | null,
  headers: Readonly<Record<string, string>>,
  at = 0,
): Answered<Name> {
  return { kind: "front_desk_answered", ask, headers, text: answer === null ? null : JSON.stringify(answer), at };
}

// What an ask carries of the page's sign-in: Sam's sign-in mark, or none; and of the Host's session, and a Guest's.
const asSam = { "Sign-In-Mark": "sign-in-mark-1" };
const asNobody = {};
const asHost = { "Start-Mark": "host-mark-1" };
const asGuest = { "Start-Mark": "guest-mark-1" };

// The Front desk's answer listing the owner's Groups: the trial Group and a Book club.
const ownersGroups = { kind: "groups", ids: ["trial", "group-2"], names: ["Trial", "Book club"] } as const;

// The trial Group, the one the Host's Start holds.
const trial = { id: "trial", name: "Trial" };

// The page of someone signed in as Sam on a phone in `languages`, its Groups known. It kept nothing but that and `kept`.
function samsPage(languages: readonly string[] = ["en-GB"], kept: Partial<PageOpening> = {}): WholePage {
  return pageAfter(signedInAsSam({}, kept, languages).page, answered("groups", ownersGroups, asSam)).page;
}

// The Host's page, after tapping Start session for the trial Group, waiting for the Front desk's answer.
function hostStarting() {
  return pageAfter(samsPage(), { kind: "start_tapped", mark: "host-mark-1", at: 0 });
}

// What the page's ask to start a session, as hostStarting taps it, carries.
const askedToStart = { ...asSam, Group: "trial", ...asHost };

// `page`, the Host's page starting a session, given `answer` by the Front desk, or none.
function startAnswered(page: WholePage, answer: Answers["start_session"] | null) {
  return pageAfter(page, answered("start_session", answer, askedToStart));
}

// The Front desk's answer that a start has begun, for a page keeping `mark`, `hosting` it or not.
function startingAnswer(mark: string, hosting: boolean) {
  const session_address = "https://session.voicewell.test";
  return { kind: "starting", mark, hosting, session_address, invite: "guest-mark-1" } as const;
}

// The Host's page, told by the Front desk its start has begun, keeping the Host mark "host-mark-1".
function hostStartingUp() {
  return startAnswered(hostStarting().page, startingAnswer("host-mark-1", true));
}

// `page` given `answer` to how its start is going, or none, when the page's own clock read `at`.
function progressed(page: WholePage, answer: Answers["start_progress"] | null, at = 0) {
  return pageAfter(
    page,
    answered("start_progress", answer, "mark" in page.place ? { "Start-Mark": page.place.mark } : {}, at),
  );
}

// The Front desk's answer that a start is at `stage`, `elapsed` of the `expected` seconds gone.
function settingUpFor(stage: "getting_a_gpu" | "setting_up", expected: number, elapsed: number, hosting = true) {
  return {
    kind: stage,
    expected_seconds: expected,
    elapsed_seconds: elapsed,
    group_name: "Book club",
    hosting,
    session_address: "https://session.voicewell.test",
    invite: "guest-mark-1",
  };
}

// The Front desk's answer that sends the Host's Phone in.
const hostsWayIn = {
  kind: "way_in",
  session_address: "https://session.voicewell.test",
  host_pass: "host-pass-1",
  invite: "guest-mark-1",
} as const;

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return progressed(hostStartingUp().page, hostsWayIn);
}

// The session's message that lets the Host's Phone in.
const hostsPhone = {
  kind: "hosts_phone",
  invite: "invite-1",
  audio_path: "/phone/audio?key=audio-key-1",
  group_name: "Book club",
};

// The Host's page in the session, told it is ready.
function hostInSession() {
  return told(hostJoining().page, [hostsPhone]);
}

// An Invite link, the Front desk's invite in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=guest-mark-1";

// The Front desk's answer that sends a Guest's Phone in, with the session's own invite.
const guestsWayIn = {
  kind: "guest_way_in",
  session_address: "https://session.voicewell.test",
  invite: "invite-1",
} as const;

// The session's message that lets a Guest's Phone in; and once more, with a new place for its audio.
const guestsPhone = { kind: "guests_phone", audio_path: "/phone/audio?key=audio-key-2", group_name: "Book club" };
const guestsPhoneAgain = { ...guestsPhone, audio_path: "/phone/audio?key=audio-key-3" };

// A Guest's page, opened from an Invite link to a running session and sent in, before the session lets it in.
function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, guestsWayIn);
}

// A Guest's page, told the session is ready, on You're invited.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return told(guestJoining(deviceLanguages).page, [guestsPhone]);
}

// An early Guest's page on You're invited, told the session is still starting, on a phone in `deviceLanguages`.
function earlyGuest(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).page, settingUpFor("getting_a_gpu", 200, 1, false), 1);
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

// The effect of asking for the mic, its audio to go to the session where `key` says.
function askingForTheMic(key: string) {
  return {
    kind: "record",
    connection: "audio",
    mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    address: `wss://session.voicewell.test/phone/audio?key=${key}`,
  };
}

// The effect of telling the session that its reader speaks `language`.
function tellingLanguage(language: string) {
  return { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language } };
}

// The effect of connecting to the session, arriving with `arrival`.
function connecting(arrival: string) {
  return {
    kind: "connect",
    connection: "text",
    within: 15,
    address: `wss://session.voicewell.test/phone?${arrival}`,
  };
}

// The conversation of the session `page` is in, though it hasn't all come.
function conversationOf(page: WholePage): ConversationPart {
  return inSession(page).conversation;
}

// Each Bubble `page` shows, in order: its Voice, its words in the Target language, then its Partial words.
function bubblesOn(page: WholePage) {
  return conversationOf(page).bubbles.map(({ voice, translated, spoken }) => [voice, text(translated), text(spoken)]);
}

// The session's message sending Bubble `id` of `voice`, its `translated` words then its Partial words, `spoken`.
function bubbleOf(id: number, voice: number, translated: readonly string[], spoken: readonly string[] = []) {
  return { kind: "bubble", id, voice, translated, spoken, heard: [], speaking: false, not_translated: false };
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
};

// The Front desk's answers that Sam is signed in, the Account standing as `standing` says; and that no one is.
function samsAccount(standing: Partial<SignedIn> = {}): SignedIn {
  return {
    kind: "signed_in",
    mark: "sign-in-mark-1",
    name: "Sam",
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
  standing: Partial<SignedIn> = {},
  kept: Partial<PageOpening> = {},
  languages: readonly string[] = ["en-GB"],
): PageStep {
  const { page } = opened(frontDesk, languages, { keptSignIn: "sign-in-mark-1", ...kept });
  return pageAfter(page, answered("account", samsAccount(standing), asSam));
}

describe("Joining a session", () => {
  test("the Host's page is sent in once the session is ready, and one tap on Join session starts the mic", () => {
    const started = hostStarting();
    const begun = hostStartingUp();
    const sentIn = hostJoining();
    const ready = hostInSession();
    const tapped = pageAfter(ready.page, { kind: "record_tapped" });
    const on = recording(tapped.page);

    expect(started.effects).toEqual([
      { kind: "keep_start", kept: JSON.stringify({ group: trial, speaks: "eng_Latn" }) },
      { kind: "keep_mark", mark: "host-mark-1" },
      asking("start_session", askedToStart),
    ]);
    expect(begun.effects).toMatchObject([
      { kind: "keep_mark", mark: "host-mark-1" },
      asking("start_progress", asHost),
      { kind: "later" },
    ]);
    expect(sentIn.effects).toEqual([connecting("host_pass=host-pass-1")]);
    // The Host chose My language before starting, so the session is told at once.
    expect(ready.effects).toEqual([tellingLanguage("eng_Latn")]);
    expect(startUpOn(ready.page, 0)).toEqual({ kind: "ready" });
    expect(tapped.effects).toEqual([askingForTheMic("audio-key-1")]);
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

    expect(page.effects).toContainEqual(asking("start_progress", asGuest));
    expect(sentIn.effects).toEqual([connecting("invite=invite-1")]);
    // Nothing of a start flashes on the way in to a session already running.
    expect([page.page, sentIn.page, invited].map((page) => startUpOn(page, 0))).toEqual([null, null, null]);
    expect(invitedOn(invited)).toEqual({ group: "Book club", speaks: "한국어", choosing: false, problem: null });
    expect(invitedOn(open)).toMatchObject({ choosing: true });
    expect(invitedOn(changed)).toMatchObject({ speaks: "English", choosing: false });
    expect(joined.effects).toEqual([tellingLanguage("eng_Latn"), askingForTheMic("audio-key-2")]);
    expect(invitedOn(joined.page)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "eng_Latn" }).page;

    expect(invitedOn(page)).toMatchObject({ problem: something });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", problem: null });
  });

  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { keptMark: "host-mark-1" };
    const reopened = samsPage(["en-GB"], kept);
    const before = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 50), 50).page;

    const waiting = progressed(reopened, settingUpFor("setting_up", 180, 50), 50).page;
    const over = progressed(reopened, { kind: "session_gone" });

    expect(opened(frontDesk, ["en-GB"], kept).effects).toContainEqual(asking("start_progress", asHost));
    expect(startUpOn(waiting, 60)).toEqual(startUpOn(before, 60));
    expect(inviteOn(waiting).link).toBe(inviteLink);
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting("host_pass=host-pass-1")]);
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
    const letIn = told(again.page, [guestsPhoneAgain]);
    const back = told(letIn.page, [bubbleOf(1, 1, ["좋은", "아침"]), bubbleOf(2, 2, ["안녕"]), korean]).page;

    expect(away.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking("start_progress", asGuest, 2),
      expect.objectContaining({ kind: "later" }),
    ]);
    expect(notYet.effects).toEqual([asking("start_progress", asGuest, 2)]);
    for (const { page } of [away, notYet, sentIn, again]) {
      expect(startUpOn(page, 200)).toMatchObject({ kind: "filling", cancellable: false });
      // It says so, as no start does.
      expect(statusOn(page, 200)).toBe(statusOn(away.page, 200));
      expect(statusOn(page, 200)).not.toBe(statusOn(hostStartingUp().page));
    }
    expect(sentIn.effects).toEqual([connecting("invite=invite-1")]);
    expect(letIn.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(startUpOn(letIn.page, 200)).toBeNull();
    expect(feedOf(conversationOn(back.place)).slice(0, 2)).toEqual(["좋은 아침", "안녕"]);
    // Its mic was on, so it is offered; one its person had turned off isn't.
    expect(wrongOn(back)).toEqual(["mic"]);
    expect(putRight(back).effects).toEqual([askingForTheMic("audio-key-3")]);
    const quiet = progressed(dropped(readyToRecord().page).page, guestsWayIn);
    expect(wrongOn(told(quiet.page, [guestsPhoneAgain]).page)).toEqual([]);
  });

  test("a phone that had yet to join stays on You're invited or gets Join session again", () => {
    const invited = dropped(guestChoosing().page).page;
    const host = progressed(dropped(hostInSession().page).page, hostsWayIn).page;

    expect(invitedOn(invited)).toMatchObject({ group: "Book club" });
    expect(startUpOn(told(host, [hostsPhone]).page, 0)).toEqual({ kind: "ready" });
  });

  test("a session that ended while the phone was away says so, on Start for its Host", () => {
    const hosts = progressed(dropped(hostRecording().page).page, { kind: "session_gone" }).page;
    const guests = progressed(dropped(guestRecording()).page, { kind: "session_gone" }).page;

    expect(startOn(hosts).problem).toEqual(something);
    expect(endOn(guests).line).toBe(endOn(told(guestRecording(), [{ kind: "session_ended" }]).page).line);
  });
});

describe("Waiting", () => {
  test("cancelling a start goes back to Start, and stops the start and its billing", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 10), 10).page;

    const cancelled = pageAfter(startingUp, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered("end_start", { kind: "start_ended" }, asHost));

    expect(startUpOn(startingUp, 20)).toMatchObject({ cancellable: true });
    expect(cancelled.effects).toContainEqual(asking("end_start", asHost));
    expect(pageAfter(hostJoining().page, { kind: "cancel_tapped" }).effects).toEqual([
      { kind: "let_go", connection: "text" },
      asking("end_start", asHost),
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
      const unreached = pageAfter(page, answered("end_start", null, asHost));
      expect(unreached).toEqual({ page, effects: [asking("end_start", asHost, 2)] });
    }
  });

  test("a start cancelled before the Front desk answers is ended at once, and again if it began all the same", () => {
    const starting = hostStarting().page;

    const cancelled = pageAfter(starting, { kind: "cancel_tapped" });

    expect(startUpOn(starting, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(cancelled.effects).toEqual([asking("end_start", asHost)]);
    // Its Cancel may have reached the Front desk first, also when another start was made since.
    const since = { ...starting, place: { ...starting.place, mark: "host-mark-2" } } as WholePage;
    for (const page of [cancelled.page, since]) {
      const began = pageAfter(page, answered("start_session", startingAnswer("host-mark-1", true), askedToStart));
      const gone = pageAfter(page, answered("start_progress", { kind: "session_gone" }, asHost));
      expect(began).toEqual({ page, effects: [asking("end_start", asHost)] });
      expect(gone).toEqual({ page, effects: [] });
    }
  });

  test("a start whose answer is lost is found again, or Start says it never began", () => {
    const lost = startAnswered(hostStarting().page, null);
    const found = progressed(lost.page, settingUpFor("getting_a_gpu", 180, 5), 5).page;
    const never = progressed(lost.page, { kind: "session_gone" }).page;

    expect(lost.effects).toEqual([asking("start_progress", asHost, 2)]);
    expect(startUpOn(lost.page, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(progressed(lost.page, null)).toEqual(lost);
    expect(startUpOn(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    // It says that the Front desk can't be reached, until it is.
    expect(statusOn(lost.page)).not.toBe(statusOn(found));
    expect(startOn(never)).toMatchObject({ problem: something });
  });

  test("how far a start has got never goes back", () => {
    const filledOn = (page: WholePage, at: number) => {
      const shown = startUpOn(page, at);
      return shown?.kind === "filling" ? shown.filled : Number.NaN;
    };
    const tapped = hostStartingUp().page;
    const slower = progressed(tapped, settingUpFor("getting_a_gpu", 600, 1), 60).page;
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
    const startingUp = progressed(hostStartingUp().page, settingUpFor("getting_a_gpu", 200, 1)).page;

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
    const ready = told(sentIn.page, [guestsPhone]);
    const tapped = pageAfter(ready.page, { kind: "record_tapped" });

    expect(invitedOn(early.page)).toMatchObject({ group: "Book club", speaks: "한국어", problem: null });
    expect(startUpOn(early.page, 1)).toBeNull();
    // The Front desk is being asked already.
    expect(early.effects).toEqual([asking("start_progress", asGuest, 2)]);
    expect(waiting.effects).toEqual([]);
    const waits = [waiting.page, settingUp.page, sentIn.page];
    for (const page of waits) {
      expect(startUpOn(page, 20)).toMatchObject({ kind: "filling", cancellable: false });
    }
    // Each stage says its own.
    expect(new Set(waits.map((page) => statusOn(page, 20))).size).toBe(3);
    expect(startUpOn(ready.page, 30)).toEqual({ kind: "ready" });
    expect(tapped.effects).toEqual([tellingLanguage("kor_Hang"), askingForTheMic("audio-key-2")]);
    expect(startUpOn(tapped.page, 30)).toBeNull();
  });

  test("who tapped Start session for a Group already starting one waits at once, and can't cancel it", () => {
    const joined = startAnswered(hostStarting().page, startingAnswer("guest-mark-1", false));

    expect(joined.effects).toContainEqual({ kind: "keep_mark", mark: "guest-mark-1" });
    expect(startUpOn(joined.page, 0)).toMatchObject({ kind: "filling", cancellable: false });
  });

  test("whose Host ends the session while it starts, or whose start fails, is told which", () => {
    const early = earlyGuest().page;
    const waiting = pageAfter(early, { kind: "join_tapped" }).page;

    const gone = [early, waiting].map((page) => endOn(progressed(page, { kind: "session_gone" }).page));
    const failed = endOn(progressed(waiting, { kind: "start_failed", why: "No GPU is free right now." }).page);
    // A link to a session already ended says only that it has ended.
    const late = endOn(progressed(opened(inviteLink, ["ko-KR"]).page, { kind: "session_gone" }).page);

    for (const end of [...gone, failed, late]) {
      expect(end).toEqual({ line: something, receipt: null, offers: null });
    }
    expect(gone[0]).toEqual(gone[1]);
    expect(new Set([gone[0], failed, late].map((end) => end?.line)).size).toBe(3);
  });
});

describe("Becoming a member", () => {
  // What a Guest's page asks with to become a Member, signed in with sign-in-mark-2, and the answers it may get.
  const headers = {
    "Sign-In-Mark": "sign-in-mark-2",
    "Session-Address": "https://session.voicewell.test",
    Invite: "invite-1",
  };
  const tap = { kind: "become_member_tapped" } as const;
  // `page` once its person has signed in with Google.
  const signedIn = (page: WholePage) =>
    [
      answered("account", signedOut, asNobody),
      { kind: "google_signed_in", idToken: "id-token-2" } as const,
      answered("sign_in", samsAccount({ mark: "sign-in-mark-2" }), { "Google-Id-Token": "id-token-2" }),
    ].reduce((at, happening) => pageAfter(at, happening).page, page);
  const became = { kind: "became_a_member", group: "group-2", name: "Book club" } as const;

  test("a Guest becomes a Member of the session's Group during it, after it, or from a link opened just too late", () => {
    const inIt = signedIn(readyToRecord().page);
    const after = told(inIt, [{ kind: "session_ended" }]).page;
    const tooLate = progressed(signedIn(opened(inviteLink, ["ko-KR"]).page), {
      kind: "session_just_ended",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    }).page;

    for (const page of [inIt, after, tooLate]) {
      const tapped = pageAfter(page, tap);
      const joined = pageAfter(tapped.page, answered("become_a_member", became, headers)).page;

      expect(memberOn(page)?.kind).toBe("offered");
      expect(tapped.effects).toEqual([asking("become_a_member", headers)]);
      expect(memberOn(tapped.page)?.kind).toBe("asking");
      expect(memberOn(joined)).toEqual({ kind: "member", text: expect.stringContaining("Book club") });
    }
    expect(endOn(tooLate)).toEqual({ line: something, receipt: null, offers: "become_a_member" });
    expect(memberOn(hostInSession().page)).toBeNull();
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const why = "Only someone in a session, or just after it ends, can join its Group.";
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const refused = pageAfter(asked, answered("become_a_member", { kind: "membership_refused", why }, headers)).page;
    const again = pageAfter(refused, tap);

    expect(memberOn(refused)).toEqual({ kind: "refused", text: why });
    expect(again.effects).toEqual([asking("become_a_member", headers)]);
    expect(memberOn(pageAfter(again.page, answered("become_a_member", null, headers)).page)).toEqual({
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
    expect(opened.effects).toEqual([asking("account", asSam)]);
    expect(pageAfter(opened.page, { kind: "menu_row_tapped", row: "credits" }).effects).toEqual([]);
    expect(wrongOn(told(low, [{ kind: "hosts_credits", low: false }]).page)).toEqual([]);
  });
});

describe("Ending a session", () => {
  // The Front desk's answer to the Host's page asking for its ended session's Receipt: `receipt`, or none kept yet.
  const receiptCame = (page: WholePage, receipt: typeof aReceipt | null = aReceipt) =>
    pageAfter(
      page,
      answered(
        "session_receipt",
        receipt === null ? { kind: "receipt_not_yet" } : { kind: "receipt_kept", receipt },
        asHost,
      ),
    );
  const hostsEnded = () => told(hostRecording().page, [{ kind: "session_ended" }]);

  test("the Host ending it is told at once that it is ending, until the Receipt comes", () => {
    const ending = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const slow = pageAfter(ending.page, { kind: "receipt_slow" }).page;

    expect(ending.effects).toEqual([
      // The Front desk is asked too, as the session never hears it on a connection that is dead but not yet closed.
      asking("end_start", asHost),
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking("session_receipt", asHost),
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
    const notYet = receiptCame(over.page, null);
    const unreached = pageAfter(notYet.page, answered("session_receipt", null, asHost));
    const slow = pageAfter(unreached.page, { kind: "receipt_slow" }).page;
    const kept = receiptCame(slow);

    expect(over.effects).toContainEqual(asking("session_receipt", asHost));
    // Nearly always there within the second, before that it is being prepared has been read.
    expect(notYet.effects).toEqual([asking("session_receipt", asHost, 0.5)]);
    expect(unreached.effects).toEqual([asking("session_receipt", asHost, 2)]);
    expect(endOn(unreached.page).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(slow).receipt).toMatchObject({ stage: "slow", came: null });
    expect(kept.effects).toEqual([]);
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
    expect(early.effects).toEqual([asking("end_start", asHost)]);
    expect(startOn(early.page)).toMatchObject({
      problem: something,
      button: { ready: false },
    });
    // An answer about its Receipt arriving after asks no more.
    expect(receiptCame(early.page, null).effects).toEqual([]);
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
  const keptStart = JSON.stringify({ group: { id: "group-2", name: "Book club" }, speaks: "kor_Hang" });
  // What a tap on Start session on `page` asks of the Front desk.
  const startedOn = (page: WholePage) =>
    pageAfter(page, { kind: "start_tapped", mark: "host-mark-2", at: 0 }).effects.find(
      ({ kind }) => kind === "ask_front_desk",
    );
  const startingWith = (group: string) =>
    asking("start_session", { ...asSam, Group: group, "Start-Mark": "host-mark-2" });
  // Taps on `page` on what opens Start's panel, and on a row of the Account in it.
  const tapped = (page: WholePage, opens: StartOpen) => pageAfter(page, { kind: "panel_tapped", opens });
  const tappedRow = (page: WholePage, row: AccountRow) => pageAfter(page, { kind: "account_row_tapped", row });

  test("a returning Host starts with one tap for the remembered Group and My language", () => {
    const { page } = signedInAsSam({}, { keptStart });

    expect(startOn(page)).toEqual({
      group: { name: "Book club", opens: null },
      speaks: "한국어",
      problem: null,
      button: { kind: "start", ready: true },
    });
    expect(startedOn(page)).toEqual(startingWith("group-2"));
  });

  test("choosing another Group shuts the list and starts the session for it", () => {
    const signedIn = signedInAsSam({}, { keptStart });
    const listed = pageAfter(signedIn.page, answered("groups", ownersGroups, asSam)).page;
    const open = tapped(listed, "groups");
    const chosen = pageAfter(open.page, { kind: "group_chosen", group: trial }).page;

    expect(signedIn.effects).toContainEqual(asking("groups", asSam));
    expect(open.effects).toEqual([asking("groups", asSam)]);
    expect(groupsShown(listed.signIn).groups).toEqual([
      { id: "trial", name: "Trial", chosen: false },
      { id: "group-2", name: "Book club", chosen: true },
    ]);
    expect(atStart(chosen).open).toBeNull();
    expect(startedOn(chosen)).toEqual(startingWith("trial"));
  });

  test("a Host with no Group makes one, named in any script, and starts the session for it", () => {
    const none = pageAfter(
      signedInAsSam().page,
      answered("groups", { kind: "groups", ids: [], names: [] }, asSam),
    ).page;
    const naming = { kind: "group_named", name: " 독서 모임 " } as const;
    const named = pageAfter(tapped(none, "new_group").page, naming);
    const unreached = pageAfter(named.page, answered("make_group", null, asSam)).page;
    const made = pageAfter(
      named.page,
      answered("make_group", { kind: "group_made", group: "group-3", name: "독서 모임" }, asSam),
    ).page;

    expect(startOn(none)).toMatchObject({
      group: { opens: "new_group" },
      problem: something,
      button: { kind: "start", ready: false },
    });
    expect(pageAfter(none, { kind: "group_named", name: "   " }).effects).toEqual([]);
    expect(named.effects).toEqual([
      asking("make_group", { ...asSam, "Group-Name": "%EB%8F%85%EC%84%9C%20%EB%AA%A8%EC%9E%84" }),
    ]);
    expect(groupsShown(named.page.signIn).making).toBe(true);
    expect(pageAfter(named.page, naming).effects).toEqual([]);
    expect(startOn(unreached).problem).toEqual(something);
    expect(atStart(unreached).open).toBe("new_group");
    expect(pageAfter(unreached, naming).effects).toHaveLength(1);
    expect(startOn(made)).toMatchObject({ group: { name: "독서 모임" }, problem: null });
    expect(atStart(made).open).toBeNull();
    expect(startedOn(made)).toEqual(startingWith("group-3"));
  });

  test("a remembered Group the Account no longer has gives way to its first", () => {
    const gone = JSON.stringify({ group: { id: "gone", name: "Gone" }, speaks: "eng_Latn" });
    const { page } = signedInAsSam({}, { keptStart: gone });
    const listed = pageAfter(page, answered("groups", ownersGroups, asSam)).page;

    expect(startOn(page)).toMatchObject({ group: { name: "Gone" } });
    expect(startOn(listed)).toMatchObject({ group: { name: "Trial" }, problem: null });
  });

  test("Start says so when the Account's Groups can't be reached, and they are asked for again", () => {
    const unreached = pageAfter(signedInAsSam().page, answered("groups", null, asSam));

    expect(startOn(unreached.page).problem).toEqual(something);
    expect(unreached.effects).toEqual([asking("groups", asSam, 2)]);
  });

  test("Start's panel opens on one thing at a time, and shuts when that is tapped again or chosen in", () => {
    const page = samsPage();
    const groups = tapped(page, "groups").page;
    const languages = tapped(groups, "languages").page;
    const account = tapped(page, "account").page;
    const refund = tappedRow(tappedRow(account, "credits").page, "refund").page;
    const made = answered("make_group", { kind: "group_made", group: "group-3", name: "Choir" }, asSam);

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

  test("the Account and its Groups are asked for again as they open, not as they shut", () => {
    const page = samsPage();
    const account = tapped(page, "account");
    const refund = tappedRow(account.page, "refund");
    const groups = tapped(page, "groups");

    expect(account.effects).toEqual([asking("account", asSam)]);
    expect(refund.effects).toEqual([asking("account", asSam)]);
    expect(groups.effects).toEqual([asking("groups", asSam)]);
    for (const shut of [
      tappedRow(refund.page, "refund"),
      tapped(account.page, "account"),
      tapped(groups.page, "groups"),
      // From the list of Groups to creating one, the Groups are open all along.
      tapped(groups.page, "new_group"),
    ]) {
      expect(shut.effects).toEqual([]);
    }
  });

  test("why a session couldn't start shows on Start until the next start or signing out", () => {
    const why = "Starting a session needs $0.14 of Credits. You have $0.00.";
    const steps = [
      [progressed(hostStartingUp().page, { kind: "start_failed", why }), why],
      [startAnswered(hostStarting().page, { kind: "start_failed", why }), why],
      [startAnswered(hostStarting().page, { kind: "all_rooms_busy" }), something],
    ] as const;

    for (const [{ page }, problem] of steps) {
      expect(startOn(page)).toMatchObject({ problem, button: { ready: true } });
      expect(startedOn(page)).toEqual(startingWith("trial"));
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
  const offeredGoogle = () => pageAfter(opened(frontDesk, ["en-GB"]).page, answered("account", signedOut, asNobody));

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = opened(frontDesk, ["en-GB"]);

    expect(opening.effects).toContainEqual(asking("account", asNobody));
    expect(accountOn(opening.page)).toBeNull();
    expect(startOn(opening.page)).toMatchObject({ group: null, button: { kind: "start", ready: false } });
    expect(offeredGoogle().effects).toEqual([{ kind: "keep_sign_in", mark: null }]);
    expect(startOn(offeredGoogle().page)).toEqual({
      group: null,
      speaks: "English",
      problem: null,
      button: { kind: "google", clientId: "client-1" },
    });
  });

  test("signing in with Google shows the Account, and lasts after a reload", () => {
    const token = { "Google-Id-Token": "id-token-1" };
    const google = pageAfter(offeredGoogle().page, { kind: "google_signed_in", idToken: "id-token-1" });
    const signedIn = pageAfter(google.page, answered("sign_in", samsAccount({ receipts: [aReceipt] }), token));

    expect(google.effects).toContainEqual(asking("sign_in", token));
    expect(signedIn.effects).toEqual([{ kind: "keep_sign_in", mark: "sign-in-mark-1" }, asking("groups", asSam)]);
    expect(opened(frontDesk, [], { keptSignIn: "sign-in-mark-1" }).effects).toContainEqual(asking("account", asSam));
    for (const { page } of [signedIn, signedInAsSam({ receipts: [aReceipt] })]) {
      expect(accountOn(page)).toMatchObject({ credits: "$5.25", receipts: [aReceipt] });
    }
  });

  test("signing out takes effect at once, whatever the Front desk answers", () => {
    const out = pageAfter(samsPage(), { kind: "sign_out_tapped" });
    const signedOutPage = pageAfter(out.page, answered("account", signedOut, asNobody)).page;

    expect(out.effects).toMatchObject([
      { kind: "keep_sign_in", mark: null },
      asking("sign_out", asSam),
      // Whether it is signed in is asked with no sign-in at all.
      asking("account", asNobody),
      { kind: "later" },
    ]);
    expect(startOn(signedOutPage).button).toEqual({ kind: "google", clientId: "client-1" });
    // Nothing the Front desk still says of the old sign-in changes anything.
    for (const page of [out.page, signedOutPage]) {
      for (const late of [
        answered("sign_out", null, asSam),
        answered("account", samsAccount(), asSam),
        answered("buy", null, asSam),
        answered("groups", ownersGroups, asSam),
      ]) {
        expect(pageAfter(page, late)).toEqual({ page, effects: [] });
      }
    }
  });

  test("back at Start with its last session over, the page asks for its Account, whose Credits have changed", () => {
    const over = told(hostRecording().page, [{ kind: "session_ended" }]).page;
    const kept = pageAfter(over, answered("session_receipt", { kind: "receipt_kept", receipt: aReceipt }, asHost)).page;
    const guests = told(guestRecording(), [{ kind: "session_ended" }]).page;
    const cancelled = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered("end_start", { kind: "start_ended" }, asHost));
    const another = { kind: "start_another_tapped" } as const;

    expect(pageAfter(kept, another).effects).toEqual([asking("account", asSam)]);
    // Its page isn't signed in.
    expect(pageAfter(guests, another).effects).toEqual([]);
    // Its bill is still open until the Front desk says the start is ending.
    expect(cancelled.effects).toEqual([asking("end_start", asHost)]);
    expect(confirmed.effects).toEqual([asking("account", asSam)]);
    // Receipts not reached stay as last shown.
    expect(pageAfter(confirmed.page, answered("account", null, asSam))).toEqual({ page: confirmed.page, effects: [] });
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

  test("a tap on Mic records on this phone, and another lets go of the mic", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });
    const off = pageAfter(recording(tapped.page).page, { kind: "mic_tapped" });

    expect(tapped.effects).toEqual([askingForTheMic("audio-key-2")]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    // The Menu shows it on from the tap that turns it on.
    expect([tapped.page, off.page].map((page) => menuOn(page)?.micOn)).toEqual([true, false]);
  });

  test("the session is told the Phone's rate and clock first, then hears each stretch numbered on from the tap", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "record_tapped" });

    const started = pageAfter(tapped.page, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = pageAfter(started.page, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = pageAfter(first.page, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

    expect(started.effects).toEqual([
      { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", rate: 44100, at: 12.5 } },
    ]);
    // Each frame: its first sample's number in 4 bytes, then each sample in 2, little-endian; 0.5 of full scale is
    // 16384 (0x4000), -0.25 is -8192 (0xE000), and 0.25 is 8192 (0x2000).
    expect(doneWithBytes(first)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0, 0, 0, 0, 0x00, 0x40, 0x00, 0x00, 0x00, 0xe0] },
    ]);
    expect(doneWithBytes(second)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [3, 0, 0, 0, 0x00, 0x00, 0x00, 0x20] },
    ]);
  });
});

describe("Showing Bubbles", () => {
  test("a Bubble sent again is replaced in place, and goes when it ends", () => {
    const two = told(readyToRecord().page, [bubbleOf(0, 0, ["좋은"]), bubbleOf(1, 2, ["네"])]).page;
    const grown = told(two, [bubbleOf(0, 1, ["좋은", "아침입니다"])]).page;
    const ended = told(grown, [{ kind: "bubble_ended", id: 0 }]).page;

    expect(bubblesOn(grown)).toEqual([
      [1, "좋은 아침입니다", ""],
      [2, "네", ""],
    ]);
    expect(bubblesOn(ended)).toEqual([[2, "네", ""]]);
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
    told(readyToRecord().page, [bubbleOf(4, 2, ["네"], ["좋아요"]), bubbleOf(5, 0, ["음"])]).page;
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
    { pays: "$5", gets: "$4.10" },
    { pays: "$10", gets: "$8.47" },
  ];
  const buy_terms = "Stripe takes its fee, then Voicewell takes 10%.";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;
  const tapped = pageAfter(buying, { kind: "buy_tapped", offer: 1 });

  test("each amount shows what it gets and what is taken from it, and opens Stripe's Checkout page", () => {
    const address = "https://checkout.stripe.test/1";
    const checkout = pageAfter(tapped.page, answered("buy", { kind: "checkout_opened", address }, asSam));

    expect(accountOn(buying)).toMatchObject({
      buys: [
        { pays: "$5", gets: "$4.10" },
        { pays: "$10", gets: "$8.47" },
      ],
      buyLine: expect.stringContaining(buy_terms),
      buyNote: null,
    });
    expect(tapped.effects).toEqual([asking("buy", { ...asSam, "Buy-Offer": "1" })]);
    expect(checkout.effects).toEqual([{ kind: "open_checkout", address }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = pageAfter(tapped.page, answered("buy", null, asSam));

    expect(unreached.effects).toEqual([{ kind: "close_checkout" }]);
    expect(accountOn(unreached.page)).toMatchObject({ buyNote: something });
    expect(pageAfter(unreached.page, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
  });
});

// The Front desk's answer that Sam is signed in, holding $8.47 of bought Credits, the Account standing as `standing` says.
function accountOfSam(standing: Partial<SignedIn>) {
  return answered("account", samsAccount({ credits: "$13.47", refundable: "$8.47", ...standing }), asSam);
}

// The page after each of `happenings` in turn, signed in to Sam's Account, holding $8.47 of bought Credits.
function onAccount(...happenings: readonly Happening[]): PageStep {
  return [accountOfSam({}), ...happenings].reduce(
    (step, happening) => pageAfter(step.page, happening),
    opened(frontDesk, [], { keptSignIn: "sign-in-mark-1" }),
  );
}

// The Front desk's answer to a refund or to deleting the Account while it hosts.
const whileHosting = { kind: "end_session_first" } as const;

describe("Refunds", () => {
  const tap = { kind: "refund_tapped" } as const;
  const askingTheAccount = asking("account", asSam);
  const once = samsAccount({ credits: "$5.00", refundable: null, refunded: "$8.47" });
  const refunded = answered("account", once, asSam);
  const refundAfter = (...happenings: readonly Happening[]) => accountOn(onAccount(...happenings).page)?.refund;

  test("Refund says what goes back to the card, then that it has, with the Credits left", () => {
    const made = onAccount(tap, answered("refund", once, asSam));
    const theAmount = expect.stringContaining("$8.47");

    expect(refundAfter()).toEqual({ line: theAmount, note: null, button: { says: theAmount, ready: true } });
    expect(onAccount(tap).effects).toEqual([asking("refund", asSam)]);
    expect(refundAfter(tap)).toMatchObject({ note: something, button: { ready: false } });
    expect(accountOn(made.page)).toMatchObject({
      credits: "$5.00",
      refund: { line: expect.not.stringContaining("$"), note: theAmount, button: null },
    });
  });

  test("a refund is refused while hosting, saying why until the Account is opened again", () => {
    const refused = answered("refund", whileHosting, asSam);

    expect(refundAfter(tap, refused)).toMatchObject({ note: something, button: { ready: true } });
    expect(refundAfter(tap, refused)?.note).not.toBe(refundAfter(tap, answered("refund", null, asSam))?.note);
    expect(refundAfter(tap, refused, { kind: "panel_tapped", opens: "account" })).toEqual(refundAfter());
  });

  test("a refund with no answer says so and may be tapped again, unless the Account says it was made", () => {
    const lost = answered("refund", null, asSam);

    expect(onAccount(tap, lost).effects).toEqual([askingTheAccount]);
    expect(refundAfter(tap, lost, accountOfSam({}))).toMatchObject({ note: something, button: { ready: true } });
    expect(refundAfter(tap, lost, refunded)).toEqual(refundAfter(refunded));
  });
});

describe("Deleting an Account", () => {
  const tap = { kind: "delete_account_tapped" } as const;
  const deletionAfter = (...happenings: readonly Happening[]) => accountOn(onAccount(...happenings).page)?.deletion;

  test("deleting the Account forgets the sign-in and offers Google's button again", () => {
    const deleted = onAccount(
      { kind: "panel_tapped", opens: "account" },
      tap,
      answered("delete_account", signedOut, asSam),
    );

    expect(onAccount(tap).effects).toEqual([asking("delete_account", asSam)]);
    expect(deletionAfter(tap)).toEqual({ note: something, ready: false });
    expect(deleted.effects).toEqual([{ kind: "keep_sign_in", mark: null }]);
    expect(startOn(deleted.page).button).toEqual({ kind: "google", clientId: "client-1" });
    expect(atStart(deleted.page).open).toBeNull();
  });

  test("an Account that couldn't be deleted says why, and may be deleted again", () => {
    const refused = deletionAfter(tap, answered("delete_account", whileHosting, asSam));
    const unreached = deletionAfter(tap, answered("delete_account", null, asSam), accountOfSam({}));

    expect([refused, unreached]).toEqual([
      { note: something, ready: true },
      { note: something, ready: true },
    ]);
    expect(refused?.note).not.toBe(unreached?.note);
  });
});

describe("The Front desk out of reach", () => {
  test("a page opening says so once the Front desk has been silent for 3 seconds, until it answers", () => {
    const { page, effects } = opened(frontDesk, ["en-GB"], { keptSignIn: "sign-in-mark-1" });
    const unanswered = { kind: "sign_in_unanswered" } as const;
    const silent = pageAfter(page, unanswered).page;
    const answers = pageAfter(silent, answered("account", signedOut, asSam)).page;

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
    const { page } = opened(frontDesk, ["en-GB"], { keptSignIn: "sign-in-mark-1", keptMark: "host-mark-1" });

    for (const text of [null, "<html>Bad Gateway</html>"]) {
      expect(pageAfter(page, { ...answered("account", null, asSam), text }).effects).toEqual([
        asking("account", asSam, 2),
      ]);
      expect(pageAfter(page, { ...answered("start_progress", null, asHost), text }).effects).toEqual([
        asking("start_progress", asHost, 2),
      ]);
    }
  });
});
