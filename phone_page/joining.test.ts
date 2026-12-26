import { describe, expect, test } from "vitest";
import { keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { pageAfter } from "./page/src/core/whole_page";
import {
  asking,
  askingForTheMic,
  bubbleOf,
  connecting,
  conversationOn,
  dropped,
  earlyGuest,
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
  progressed,
  putRight,
  readyToRecord,
  recording,
  samsPage,
  settingUpFor,
  something,
  start,
  statusOn,
  tellingLanguage,
  told,
  trial,
  wrongOn,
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

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "eng_Latn" }).page;

    expect(invitedOn(page)).toMatchObject({ line: something, ready: false });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", ready: true });
    expect(invitedOn(page)?.line).not.toBe(invitedOn(chosen)?.line);
  });
});

describe("Joining with the mic or without", () => {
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

  test("whoever joins without the mic reads the session and sends no sound, and is asked once more before it turns on", () => {
    const guest = guestReading();
    const host = pageAfter(hostInSession().page, { kind: "join_tapped", mic: false });
    const both = { kor_Hang: guest, eng_Latn: host };

    expect(guest.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(host.effects).toEqual([]);
    for (const [language, { page }] of Object.entries(both)) {
      const reads = told(page, [
        languagesTold([language], { change: "joined", language, yours: true }),
        bubbleOf({ id: 1, voice: 1, final: ["좋은"] }),
      ]).page;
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
});

describe("Coming late or again", () => {
  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { key: "host-key-1" };
    const reopened = samsPage(["en-GB"], kept);
    const before = progressed(
      hostStartingUp().page,
      settingUpFor("setting_up", { expected: 180, elapsed: 50 }),
      50,
    ).page;

    const waiting = progressed(reopened, settingUpFor("setting_up", { expected: 180, elapsed: 50 }), 50).page;
    const over = progressed(reopened, isOver);

    expect(opened(FRONT_DESK, ["en-GB"], kept).effects).toContainEqual(asking(followAsHost));
    expect(startUpShown(waiting, 60)).toEqual(startUpShown(before, 60));
    expect(inviteOn(waiting).link).toBe(INVITE_LINK);
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting("host-key-1")]);
    expect(startShown(over.page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a Guest who joins late sees all that was said before at once", () => {
    const sending = told(readyToRecord().page, [
      languagesTold(["eng_Latn"], { change: "joined", language: null, yours: true }),
      bubbleOf({ id: 1, voice: 1, final: ["좋은"] }),
      bubbleOf({ id: 2, voice: 2, final: ["아침"] }),
    ]).page;
    const here = told(sending, [
      languagesTold(["eng_Latn", "kor_Hang"], { change: "joined", language: "kor_Hang", yours: true }),
    ]).page;

    expect(conversationOn(sending)).toBeNull();
    expect(feedOf(conversationOn(here)).slice(0, 2)).toEqual(["좋은", "아침"]);
  });
});

describe("Losing the connection", () => {
  test("a page whose connection drops says so and gets back in by itself, needing a tap only for the mic", () => {
    const korean = languagesTold(["kor_Hang"], { change: "joined", language: "kor_Hang", yours: true });
    const shown = told(guestRecording(), [bubbleOf({ id: 1, voice: 1, final: ["좋은"] }), korean]).page;

    const away = dropped(shown);
    const notYet = progressed(away.page, settingUpFor("setting_up", { expected: 180, elapsed: 200 }));
    const sentIn = progressed(notYet.page, guestsWayIn);
    const again = progressed(dropped(sentIn.page).page, guestsWayIn);
    const inAgain = told(again.page, [letInAgain]);
    const back = told(inAgain.page, [
      bubbleOf({ id: 1, voice: 1, final: ["좋은", "아침"] }),
      bubbleOf({ id: 2, voice: 2, final: ["안녕"] }),
      korean,
    ]).page;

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
