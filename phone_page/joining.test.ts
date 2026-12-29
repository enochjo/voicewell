import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import {
  asking,
  askingAfter,
  askingForTheMic,
  bubbleOf,
  caughtUp,
  conversationOn,
  dropped,
  ENGLISH,
  earlyGuest,
  endOn,
  FRONT_DESK,
  feedOf,
  followAsGuest,
  followAsHost,
  GUESTS_KEY,
  guestChoosing,
  guestJoining,
  guestReading,
  guestRecording,
  guestsWayIn,
  HOSTS_KEY,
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
  KOREAN,
  letIn,
  letInAgain,
  opened,
  pageAfter,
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

function connecting(key: string) {
  return {
    kind: "connect",
    connection: "text",
    address: "wss://session.voicewell.test/phone",
    first: { kind: "arrived", key },
  };
}

describe("Joining a session", () => {
  test("the Host's page is sent in once the session is ready, and one tap on Join session starts the mic", () => {
    const started = hostStarting();
    const begun = hostStartingUp();
    const sentIn = hostJoining();
    const ready = hostInSession();
    const tapped = pageAfter(ready.page, { kind: "join_tapped", mic: true });
    const on = recording(tapped.page);

    expect(started.effects).toEqual([
      keeping({ key: HOSTS_KEY, lastStart: { group: trial, speaks: ENGLISH } }),
      asking(start),
    ]);
    expect(begun.effects).toMatchObject([keeping({ key: HOSTS_KEY }), asking(followAsHost), { kind: "later" }]);
    expect(sentIn.effects).toEqual([connecting(HOSTS_KEY)]);
    expect(ready.effects).toEqual([tellingLanguage(ENGLISH)]);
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
    const changed = pageAfter(open, { kind: "speaks_chosen", language: ENGLISH }).page;
    const joined = pageAfter(changed, { kind: "join_tapped", mic: true });

    expect(page.effects).toContainEqual(asking(followAsGuest));
    expect(sentIn.effects).toEqual([connecting(GUESTS_KEY)]);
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
    expect(joined.effects).toEqual([tellingLanguage(ENGLISH), askingForTheMic]);
    expect(invitedOn(joined.page)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: ENGLISH }).page;

    expect(invitedOn(page)).toMatchObject({ line: something, ready: false });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", ready: true });
    expect(invitedOn(page)?.line).not.toBe(invitedOn(chosen)?.line);
  });
});

describe("Joining with the mic or without", () => {
  const menuAsks = (page: PageHeld) => {
    const mic = menuShown(page)?.mic;
    return mic?.kind === "asks" ? mic.asks : null;
  };

  test("whoever could turn the mic on is told where its sound goes, in the same words, and the Host to tell the room", () => {
    const early = pageAfter(earlyGuest().page, { kind: "join_tapped", mic: false }).page;
    const guests = [
      startUpShown(early, 5)?.micAsks,
      startUpShown(told(progressed(early, guestsWayIn).page, [letIn]).page, 5)?.micAsks,
      menuAsks(guestReading().page),
    ];
    const invited = invitedOn(guestChoosing().page)?.line;
    const hosts = [
      startUpShown(hostStarting().page, 0)?.micAsks,
      startUpShown(hostJoining().page, 5)?.micAsks,
      startUpShown(hostInSession().page, 5)?.micAsks,
      menuAsks(pageAfter(hostInSession().page, { kind: "join_tapped", mic: false }).page),
    ];

    expect(new Set([invited, ...guests]).size).toBe(1);
    expect(new Set(hosts).size).toBe(1);
    expect([guests[0], hosts[0]]).toEqual([expect.stringContaining("Anthropic"), expect.stringContaining("Anthropic")]);
    expect(hosts[0]).not.toBe(guests[0]);
    expect(startUpShown(dropped(guestReading().page).page, 5)).toMatchObject({ micAsks: null });
  });

  test("whoever joins without the mic reads the session and sends no sound, and is asked once more before it turns on", () => {
    const guest = guestReading();
    const host = pageAfter(hostInSession().page, { kind: "join_tapped", mic: false });

    expect(guest.effects).toEqual([tellingLanguage(KOREAN)]);
    expect(host.effects).toEqual([]);
    for (const { page } of [guest, host]) {
      const reads = told(page, [caughtUp, bubbleOf({ id: 1, caption: "좋은" })]).page;
      const out = pageAfter(reads, { kind: "menu_pulled", out: true }).page;
      const tapsMic = { kind: "menu_row_tapped", row: "mic" } as const;
      const asked = pageAfter(out, tapsMic);
      const agreed = pageAfter(asked.page, { kind: "turn_on_mic_tapped" });

      expect(startUpShown(page, 0)).toBeNull();
      expect(feedOf(conversationOn(reads))).toEqual(["좋은"]);
      expect(menuShown(reads)?.rows).toContainEqual({ name: "mic", danger: false, tapped: tapsMic });
      expect([wrongOn(reads), menuShown(reads)?.mic.kind]).toEqual([[], "asks"]);
      expect(asked.effects).toEqual([]);
      expect(menuShown(asked.page)).toMatchObject({ out: true, open: "mic", mic: { kind: "asks", asks: something } });
      expect(menuShown(pageAfter(asked.page, tapsMic).page)?.open).toBeNull();
      expect(agreed.effects).toEqual([askingForTheMic]);
      expect(menuShown(agreed.page)).toMatchObject({ out: true, open: null, mic: { kind: "switch", on: true } });
    }
  });
});

describe("Coming late or again", () => {
  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { key: HOSTS_KEY };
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
    expect(inviteOn(waiting)?.link).toBe(INVITE_LINK);
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting(HOSTS_KEY)]);
    expect(startShown(over.page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a Guest who joins late sees all that was said before at once", () => {
    const sending = told(readyToRecord().page, [
      bubbleOf({ id: 1, caption: "좋은" }),
      bubbleOf({ id: 2, caption: "아침" }),
    ]).page;
    const here = told(sending, [caughtUp]).page;

    expect(conversationOn(sending)).toBeNull();
    expect(feedOf(conversationOn(here)).slice(0, 2)).toEqual(["좋은", "아침"]);
  });
});

describe("Losing the connection", () => {
  test("a page whose connection drops says so and gets back in by itself, needing a tap only for the mic", () => {
    const shown = told(guestRecording(), [bubbleOf({ id: 1, caption: "좋은" }), caughtUp]).page;

    const away = dropped(shown);
    const notYet = progressed(away.page, settingUpFor("setting_up", { expected: 180, elapsed: 200 }));
    const sentIn = progressed(notYet.page, guestsWayIn);
    const again = progressed(dropped(sentIn.page).page, guestsWayIn);
    const inAgain = told(again.page, [letInAgain]);
    const back = told(inAgain.page, [
      bubbleOf({ id: 1, caption: "좋은 아침" }),
      bubbleOf({ id: 2, caption: "안녕" }),
      caughtUp,
    ]).page;

    expect(away.effects).toEqual([
      askingAfter(2, followAsGuest),
      expect.objectContaining({ kind: "later" }),
      { kind: "let_go", connection: "audio" },
      { kind: "let_go", connection: "text" },
    ]);
    expect(notYet.effects).toEqual([askingAfter(2, followAsGuest)]);
    for (const { page } of [away, notYet, sentIn, again]) {
      expect(startUpShown(page, 200)).toMatchObject({ kind: "filling", cancellable: false });
      expect(statusOn(page, 200)).toBe(statusOn(away.page, 200));
      expect(statusOn(page, 200)).not.toBe(statusOn(hostStartingUp().page));
    }
    expect(sentIn.effects).toEqual([connecting(GUESTS_KEY)]);
    expect(inAgain.effects).toEqual([tellingLanguage(KOREAN)]);
    expect(startUpShown(inAgain.page, 200)).toBeNull();
    expect(feedOf(conversationOn(back)).slice(0, 2)).toEqual(["좋은 아침", "안녕"]);
    expect(wrongOn(back)).toEqual(["mic"]);
    expect(putRight(back).effects).toEqual([askingForTheMic]);
    const quiet = progressed(dropped(readyToRecord().page).page, guestsWayIn);
    expect(wrongOn(told(quiet.page, [letInAgain]).page)).toEqual([]);
  });

  test("a phone reading without its mic gets back in still reading, with nothing said to be wrong", () => {
    const back = told(progressed(dropped(guestReading().page).page, guestsWayIn).page, [letInAgain]);

    expect(back.effects).toEqual([tellingLanguage(KOREAN)]);
    expect(startUpShown(back.page, 0)).toBeNull();
    expect(wrongOn(back.page)).toEqual([]);
    expect(menuShown(back.page)).toMatchObject({ mic: { kind: "asks", asks: something } });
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
