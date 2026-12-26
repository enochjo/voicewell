import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  aReceipt,
  asking,
  askingForTheMic,
  bubbleOf,
  connecting,
  conversationOn,
  dropped,
  earlyGuest,
  endIt,
  endOn,
  FRONT_DESK,
  feedOf,
  followAsGuest,
  followAsHost,
  guestChoosing,
  guestJoining,
  guestReading,
  guestRecording,
  guestsWayIn,
  hostInSession,
  hostJoining,
  hostRecording,
  hostStarting,
  hostStartingUp,
  hostsWayIn,
  INVITE_LINK,
  invitedOn,
  inviteOn,
  isOver,
  languagesTold,
  letIn,
  letInAgain,
  opened,
  openedAgain,
  progressed,
  putRight,
  readyToRecord,
  recording,
  samsAccount,
  samsPage,
  seeAccount,
  seeReceipt,
  settingUpFor,
  something,
  start,
  startAnswered,
  statusOn,
  tellingLanguage,
  told,
  trial,
  wrongOn,
  yours,
} from "./played_page";

describe("Joining a session", () => {
  test("the Host's page is sent in once the session is ready, and one tap on Join session starts the mic", () => {
    const started = hostStarting();
    const begun = hostStartingUp();
    const sentIn = hostJoining();
    const ready = hostInSession();
    const tapped = pageAfter(ready.page, { kind: "join_tapped", mic: true });
    const on = recording(tapped.page);

    expect(started.effects).toEqual([
      keeping({ key: "host-key-1", lastStart: { group: trial, speaks: "eng_Latn" } }),
      asking(start),
    ]);
    expect(begun.effects).toMatchObject([keeping({ key: "host-key-1" }), asking(followAsHost), { kind: "later" }]);
    expect(sentIn.effects).toEqual([connecting("host-key-1")]);
    expect(ready.effects).toEqual([tellingLanguage("eng_Latn")]);
    expect(startUpShown(ready.page, 0)).toMatchObject({ kind: "ready" });
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(on.effects).toMatchObject([{ kind: "tell_session", message: { kind: "tapped_to_record" } }]);
    expect(startUpShown(on.page, 0)).toBeNull();
    expect(startUpShown(pageAfter(on.page, { kind: "mic_tapped" }).page, 0)).toBeNull();
  });

  test("a Guest sees whose session it is and the phone's language, and joins with one tap", () => {
    const page = opened(INVITE_LINK, ["ko-KR"]);
    const sentIn = guestJoining();
    const invited = guestChoosing().page;
    const open = pageAfter(invited, { kind: "invited_languages_tapped" }).page;
    const changed = pageAfter(open, { kind: "speaks_chosen", language: "eng_Latn" }).page;
    const joined = pageAfter(changed, { kind: "join_tapped", mic: true });

    expect(page.effects).toContainEqual(asking(followAsGuest));
    expect(sentIn.effects).toEqual([connecting("guest-key-1")]);
    expect([page.page, sentIn.page, invited].map((each) => startUpShown(each, 0))).toEqual([null, null, null]);
    expect(invitedOn(invited)).toEqual({
      group: "Book club",
      speaks: "한국어",
      choosing: false,
      line: something,
      ready: true,
    });
    expect(invitedOn(open)).toMatchObject({ choosing: true });
    expect(invitedOn(changed)).toMatchObject({ speaks: "English", choosing: false });
    expect(joined.effects).toEqual([tellingLanguage("eng_Latn"), askingForTheMic]);
    expect(invitedOn(joined.page)).toBeNull();
  });

  test("whoever could turn the mic on is told where its sound goes, in the same words, and the Host to tell the room", () => {
    const early = pageAfter(earlyGuest().page, { kind: "join_tapped", mic: false }).page;
    const guests = [
      startUpShown(early, 5),
      startUpShown(told(progressed(early, guestsWayIn).page, [letIn]).page, 5),
      menuShown(guestReading().page),
    ].map((shown) => shown?.micAsks);
    const invited = invitedOn(guestChoosing().page)?.line;
    const hosts = [
      startUpShown(hostStarting().page, 0),
      startUpShown(hostJoining().page, 5),
      startUpShown(hostInSession().page, 5),
      menuShown(pageAfter(hostInSession().page, { kind: "join_tapped", mic: false }).page),
    ].map((shown) => shown?.micAsks);

    expect(new Set([invited, ...guests]).size).toBe(1);
    expect(new Set(hosts).size).toBe(1);
    expect(guests[0]).toContain("Anthropic");
    expect(hosts[0]).toContain(guests[0]);
    expect(hosts[0]).not.toBe(guests[0]);
    expect(startUpShown(dropped(guestReading().page).page, 5)).toMatchObject({ micAsks: null });
  });

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "eng_Latn" }).page;

    expect(invitedOn(page)).toMatchObject({ line: something, ready: false });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", ready: true });
    expect(invitedOn(page)?.line).not.toBe(invitedOn(chosen)?.line);
  });

  test("whoever joins without the mic reads the session and sends no sound, and is asked once more before it turns on", () => {
    const guest = guestReading();
    const host = pageAfter(hostInSession().page, { kind: "join_tapped", mic: false });
    const both = { kor_Hang: guest, eng_Latn: host };

    expect(guest.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(host.effects).toEqual([]);
    for (const [language, { page }] of Object.entries(both)) {
      const reads = told(page, [languagesTold([language], "joined", language, true), bubbleOf(1, 1, ["좋은"])]).page;
      const out = pageAfter(reads, { kind: "menu_pulled", out: true }).page;
      const asked = pageAfter(out, { kind: "mic_tapped" });
      const agreed = pageAfter(asked.page, { kind: "turn_on_mic_tapped" });

      expect(startUpShown(page, 0)).toBeNull();
      expect(feedOf(conversationOn(reads))).toEqual(["좋은"]);
      expect([wrongOn(reads), menuShown(reads)?.micOn]).toEqual([[], false]);
      expect(asked.effects).toEqual([]);
      expect(menuShown(asked.page)).toMatchObject({ out: true, open: "mic", micOn: false, micAsks: something });
      expect(menuShown(pageAfter(asked.page, { kind: "mic_tapped" }).page)?.open).toBeNull();
      expect(agreed.effects).toEqual([askingForTheMic]);
      expect(menuShown(agreed.page)).toMatchObject({ out: true, open: null, micOn: true, micAsks: null });
    }
  });

  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { key: "host-key-1" };
    const reopened = samsPage(["en-GB"], kept);
    const before = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 50), 50).page;

    const waiting = progressed(reopened, settingUpFor("setting_up", 180, 50), 50).page;
    const over = progressed(reopened, isOver);

    expect(opened(FRONT_DESK, ["en-GB"], kept).effects).toContainEqual(asking(followAsHost));
    expect(startUpShown(waiting, 60)).toEqual(startUpShown(before, 60));
    expect(inviteOn(waiting).link).toBe(INVITE_LINK);
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting("host-key-1")]);
    expect(startShown(over.page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a Guest who joins late sees all that was said before at once", () => {
    const sending = told(readyToRecord().page, [
      languagesTold(["eng_Latn"], "joined", null, true),
      bubbleOf(1, 1, ["좋은"]),
      bubbleOf(2, 2, ["아침"]),
    ]).page;
    const here = told(sending, [languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", true)]).page;

    expect(conversationOn(sending)).toBeNull();
    expect(feedOf(conversationOn(here)).slice(0, 2)).toEqual(["좋은", "아침"]);
  });
});

describe("Losing the connection", () => {
  test("a page whose connection drops says so and gets back in by itself, needing a tap only for the mic", () => {
    const korean = languagesTold(["kor_Hang"], "joined", "kor_Hang", true);
    const shown = told(guestRecording(), [bubbleOf(1, 1, ["좋은"]), korean]).page;

    const away = dropped(shown);
    const notYet = progressed(away.page, settingUpFor("setting_up", 180, 200));
    const sentIn = progressed(notYet.page, guestsWayIn);
    const again = progressed(dropped(sentIn.page).page, guestsWayIn);
    const inAgain = told(again.page, [letInAgain]);
    const back = told(inAgain.page, [bubbleOf(1, 1, ["좋은", "아침"]), bubbleOf(2, 2, ["안녕"]), korean]).page;

    expect(away.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking(followAsGuest, 2),
      expect.objectContaining({ kind: "later" }),
    ]);
    expect(notYet.effects).toEqual([asking(followAsGuest, 2)]);
    for (const { page } of [away, notYet, sentIn, again]) {
      expect(startUpShown(page, 200)).toMatchObject({ kind: "filling", cancellable: false });
      expect(statusOn(page, 200)).toBe(statusOn(away.page, 200));
      expect(statusOn(page, 200)).not.toBe(statusOn(hostStartingUp().page));
    }
    expect(sentIn.effects).toEqual([connecting("guest-key-1")]);
    expect(inAgain.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(startUpShown(inAgain.page, 200)).toBeNull();
    expect(feedOf(conversationOn(back)).slice(0, 2)).toEqual(["좋은 아침", "안녕"]);
    expect(wrongOn(back)).toEqual(["mic"]);
    expect(putRight(back).effects).toEqual([askingForTheMic]);
    const quiet = progressed(dropped(readyToRecord().page).page, guestsWayIn);
    expect(wrongOn(told(quiet.page, [letInAgain]).page)).toEqual([]);
  });

  test("a phone reading without its mic gets back in still reading, with nothing said to be wrong", () => {
    const back = told(progressed(dropped(guestReading().page).page, guestsWayIn).page, [letInAgain]);

    expect(back.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(startUpShown(back.page, 0)).toBeNull();
    expect(wrongOn(back.page)).toEqual([]);
    expect(menuShown(back.page)).toMatchObject({ micOn: false, micAsks: something });
  });

  test("a phone that had yet to join stays on You're invited or gets Join session again", () => {
    const invited = dropped(guestChoosing().page).page;
    const host = progressed(dropped(hostInSession().page).page, hostsWayIn).page;

    expect(invitedOn(invited)).toMatchObject({ group: "Book club" });
    expect(startUpShown(told(host, [letIn]).page, 0)).toMatchObject({ kind: "ready" });
  });

  test("a session that ended while the phone was away says so, on Start for its Host", () => {
    const hosts = progressed(dropped(hostRecording().page).page, isOver).page;
    const guests = progressed(dropped(guestRecording()).page, isOver).page;

    expect(startShown(hosts).problem).toEqual(something);
    expect(endOn(guests).line).toBe(endOn(told(guestRecording(), [{ kind: "session_ended" }]).page).line);
  });
});

describe("Waiting", () => {
  test("cancelling a start goes back to Start, and stops the start and its billing", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("setting_up", 180, 10), 10).page;

    const cancelled = pageAfter(startingUp, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));

    expect(startUpShown(startingUp, 20)).toMatchObject({ cancellable: true });
    expect(cancelled.effects).toContainEqual(asking(endIt));
    expect(pageAfter(hostJoining().page, { kind: "cancel_tapped" }).effects).toEqual([
      { kind: "let_go", connection: "text" },
      asking(endIt),
    ]);
    expect(startShown(cancelled.page)).toMatchObject({
      problem: something,
      button: { kind: "start", ready: false },
    });
    expect(startShown(confirmed.page)).toMatchObject({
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
    const stopped = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));
    const heard = stopped.page;
    const another = pageAfter(heard, { kind: "start_tapped", key: "host-key-2", at: 9 }).page;

    expect(startUpShown(starting, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(cancelled.effects).toEqual([asking(endIt)]);
    expect(startShown(heard)).toMatchObject({ problem: null, button: { ready: true } });
    for (const page of [cancelled.page, heard, another]) {
      for (const answer of [yours(true), null]) {
        expect(startAnswered(page, answer)).toEqual({ page, effects: [asking(endIt)] });
      }
    }
    expect(openedAgain(FRONT_DESK, hostStarting(), cancelled, stopped).effects).toContainEqual(asking(followAsHost));
  });

  test("a Host's page opened again in a live session offers no Cancel, which would end it for everyone", () => {
    const reopened = samsPage(["en-GB"], { key: "host-key-1" });
    const live = progressed(reopened, hostsWayIn).page;
    const waited = progressed(progressed(reopened, settingUpFor("setting_up", 180, 50), 50).page, hostsWayIn).page;

    expect(startUpShown(live, 60)).toMatchObject({ kind: "filling", cancellable: false });
    expect(startUpShown(waited, 60)).toMatchObject({ kind: "filling", cancellable: true });
  });

  test("a start whose answer is lost is found again, or Start says it never began", () => {
    const lost = startAnswered(hostStarting().page, null);
    const found = progressed(lost.page, settingUpFor("renting", 180, 5), 5).page;
    const never = progressed(lost.page, isOver).page;

    expect(lost.effects).toEqual([asking(followAsHost, 2)]);
    expect(startUpShown(lost.page, 0)).toMatchObject({ kind: "filling", cancellable: true });
    expect(progressed(lost.page, null)).toEqual(lost);
    expect(startUpShown(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    expect(statusOn(lost.page)).not.toBe(statusOn(found));
    expect(startShown(never)).toMatchObject({ problem: something });
  });

  test("a page opened again before its start was answered gets back to that start, and can cancel it", () => {
    const starting = hostStarting();
    const lost = startAnswered(starting.page, null);
    const reopened = openedAgain(FRONT_DESK, starting, lost);
    const signedIn = pageAfter(reopened.page, answered(seeAccount, samsAccount())).page;
    const found = progressed(signedIn, settingUpFor("renting", 180, 5), 5).page;

    expect(reopened.effects).toContainEqual(asking(followAsHost));
    expect(startUpShown(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    expect(pageAfter(found, { kind: "cancel_tapped" }).effects).toEqual([asking(endIt)]);
    expect(startShown(progressed(signedIn, isOver).page)).toMatchObject({ problem: null, button: { ready: true } });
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
    const another = pageAfter(samsPage(), { kind: "start_tapped", key: "host-key-2", at: 0 });
    const followed = (...steps: readonly PageStep[]) =>
      openedAgain(FRONT_DESK, starting, ...steps).effects.flatMap((effect) =>
        effect.kind === "ask_front_desk" && effect.asked.kind === "follow_start" ? [effect.asked.key] : [],
      );

    expect(startShown(failed.page).problem).toEqual(something);
    expect(startShown(openedAgain(FRONT_DESK, starting, begun, failed).page).problem).toBeNull();
    expect([followed(begun, failed), followed(busy), followed(joined, guests)]).toEqual([[], [], []]);
    expect([followed(begun, ended), followed(begun, ended, receiptCame)]).toEqual([["host-key-1"], []]);
    expect(followed(begun, another, failed)).toEqual(["host-key-2"]);
  });

  test("how far a start has got never goes back", () => {
    const filledOn = (page: PageHeld, at: number) => {
      const shown = startUpShown(page, at);
      return shown?.kind === "filling" ? shown.filled : Number.NaN;
    };
    const tapped = hostStartingUp().page;
    const slower = progressed(tapped, settingUpFor("renting", 600, 1), 60).page;
    const quicker = progressed(slower, settingUpFor("setting_up", 90, 2), 62).page;
    const sentIn = progressed(quicker, hostsWayIn, 64).page;

    expect(filledOn(tapped, 60)).toBeCloseTo(1 / 3);
    expect(filledOn(slower, 60)).toBeCloseTo(1 / 3);
    expect(filledOn(quicker, 62)).toBeGreaterThan(filledOn(slower, 62));
    expect(filledOn(sentIn, 64)).toBeGreaterThanOrEqual(filledOn(quicker, 64));
  });
});

describe("An early Guest", () => {
  test("waits as the Host does but can't cancel, then taps once more to start the mic", () => {
    const early = earlyGuest();
    const waiting = pageAfter(early.page, { kind: "join_tapped", mic: true });
    const settingUp = progressed(waiting.page, settingUpFor("setting_up", 200, 10, false), 10);
    const sentIn = progressed(settingUp.page, guestsWayIn, 20);
    const ready = told(sentIn.page, [letIn]);
    const tapped = pageAfter(ready.page, { kind: "join_tapped", mic: true });

    expect(invitedOn(early.page)).toMatchObject({ group: "Book club", speaks: "한국어", ready: true });
    expect(startUpShown(early.page, 1)).toBeNull();
    expect(early.effects).toEqual([asking(followAsGuest, 2)]);
    expect(waiting.effects).toEqual([]);
    const waits = [waiting.page, settingUp.page, sentIn.page];
    for (const page of waits) {
      expect(startUpShown(page, 20)).toMatchObject({ kind: "filling", cancellable: false });
    }
    expect(new Set(waits.map((page) => statusOn(page, 20))).size).toBe(3);
    expect(startUpShown(ready.page, 30)).toMatchObject({ kind: "ready" });
    expect(tapped.effects).toEqual([tellingLanguage("kor_Hang"), askingForTheMic]);
    expect(startUpShown(tapped.page, 30)).toBeNull();
  });

  test("who tapped Start session for a Group already starting one waits at once, and can't cancel it", () => {
    const joined = startAnswered(hostStarting().page, yours(false));

    expect(joined.effects).toContainEqual(keeping({ key: "guest-key-1" }));
    expect(startUpShown(joined.page, 0)).toMatchObject({ kind: "filling", cancellable: false });
  });

  test("whose Host ends the session while it starts, or whose start fails, is told which", () => {
    const early = earlyGuest().page;
    const waiting = pageAfter(early, { kind: "join_tapped", mic: true }).page;

    const over = [early, waiting].map((page) => progressed(page, isOver).page);
    const couldNotStart = progressed(waiting, { kind: "start_failed", why: "No GPU is free right now." }).page;
    const opensLate = progressed(opened(INVITE_LINK, ["ko-KR"]).page, isOver).page;
    const sleptThroughIt = progressed(waiting, { ...isOver, was_live: true }).page;

    for (const page of [...over, couldNotStart, opensLate]) {
      expect(endOn(page)).toEqual({ line: something, receipt: null });
    }
    expect(endOn(sleptThroughIt)).toEqual(endOn(opensLate));
    const gone = over.map((page) => endOn(page));
    const [failed, late] = [endOn(couldNotStart), endOn(opensLate)];
    expect(gone[0]).toEqual(gone[1]);
    expect(new Set([gone[0], failed, late].map((end) => end?.line)).size).toBe(3);
  });
});
