import { describe, expect, test } from "vitest";
import { keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  asking,
  askingForTheMic,
  bubbleOf,
  caughtUp,
  connecting,
  conversationOn,
  dropped,
  endOn,
  FRONT_DESK,
  feedOf,
  followAsGuest,
  followAsHost,
  GUEST_KEY,
  guestChoosing,
  guestJoining,
  guestRecording,
  guestsWayIn,
  HOST_KEY,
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
  letIn,
  letInAgain,
  opened,
  progressed,
  putRight,
  readyToRecord,
  recording,
  samsAccount,
  samsPage,
  seeAccount,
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
    const tapped = pageAfter(ready.page, { kind: "join_tapped" });
    const on = recording(tapped.page);

    expect(started.effects).toEqual([
      keeping({ key: HOST_KEY, lastStart: { group: trial, speaks: "eng_Latn", speechModels: null } }),
      asking(start),
    ]);
    expect(begun.effects).toMatchObject([keeping({ key: HOST_KEY }), asking(followAsHost), { kind: "later" }]);
    expect(sentIn.effects).toEqual([connecting(HOST_KEY)]);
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
    const joined = pageAfter(changed, { kind: "join_tapped" });

    expect(page.effects).toContainEqual(asking(followAsGuest));
    expect(sentIn.effects).toEqual([connecting(GUEST_KEY)]);
    expect([page.page, sentIn.page, invited].map((each) => startUpShown(each, 0))).toEqual([null, null, null]);
    expect(invitedOn(invited)).toEqual({
      group: "Book club",
      speaks: "한국어",
      choosing: false,
      line: null,
      ready: true,
    });
    expect(invitedOn(open)).toMatchObject({ choosing: true });
    expect(invitedOn(changed)).toMatchObject({ speaks: "English", choosing: false });
    expect(joined.effects).toEqual([tellingLanguage("eng_Latn"), askingForTheMic]);
    expect(invitedOn(joined.page)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read can't join until one is chosen", () => {
    const { page } = guestChoosing(["pt-BR", "pt", "en-US", "en"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "eng_Latn" }).page;

    expect(invitedOn(page)).toMatchObject({ line: something, ready: false });
    expect(invitedOn(chosen)).toMatchObject({ speaks: "English", line: null, ready: true });
  });
});

describe("Refusing the mic", () => {
  test("whoever refuses it still gets in and reads, and Mic in the Menu asks for it again at once", () => {
    for (const { page: ready } of [guestChoosing(), hostInSession()]) {
      const asked = pageAfter(ready, { kind: "join_tapped" }).page;
      const refused = pageAfter(asked, { kind: "recorder_failed" }).page;
      const reads = told(refused, [caughtUp, bubbleOf({ id: 1, caption: "좋은" })]).page;
      const out = pageAfter(reads, { kind: "menu_pulled", out: true }).page;
      const again = pageAfter(out, { kind: "mic_tapped" });

      expect(feedOf(conversationOn(reads))).toEqual(["좋은"]);
      expect(menuShown(out)).toMatchObject({ out: true, micOn: false });
      expect(again.effects).toEqual([askingForTheMic]);
      expect(menuShown(again.page)).toMatchObject({ out: true, open: null, micOn: true });
    }
  });
});

describe("Coming late or again", () => {
  test("the Host's page opened again goes back to its start, or offers Start once the session is over", () => {
    const kept = { key: HOST_KEY };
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
    expect(progressed(waiting, hostsWayIn).effects).toEqual([connecting(HOST_KEY)]);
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
    expect(sentIn.effects).toEqual([connecting(GUEST_KEY)]);
    expect(inAgain.effects).toEqual([tellingLanguage("kor_Hang")]);
    expect(startUpShown(inAgain.page, 200)).toBeNull();
    expect(feedOf(conversationOn(back)).slice(0, 2)).toEqual(["좋은 아침", "안녕"]);
    expect(wrongOn(back)).toEqual(["mic"]);
    expect(putRight(back).effects).toEqual([askingForTheMic]);
  });

  test("a phone that had yet to join stays on You're invited or gets Join session again", () => {
    const invited = dropped(guestChoosing().page).page;
    const host = progressed(dropped(hostInSession().page).page, hostsWayIn).page;

    expect(invitedOn(invited)).toMatchObject({ group: "Book club" });
    expect(startUpShown(told(host, [letIn]).page, 0)).toMatchObject({ kind: "ready" });
  });

  test("a session that ended while the phone was away says so, on Start for its Host, in a Group or not", () => {
    const hosts = progressed(dropped(hostRecording().page).page, isOver).page;
    const inNoGroup = pageAfter(hosts, answered(seeAccount, samsAccount({ groups: [] }))).page;
    const guests = progressed(dropped(guestRecording()).page, isOver).page;

    expect(startShown(hosts).problem).toEqual(something);
    expect(startShown(inNoGroup).problem).toBe(startShown(hosts).problem);
    expect(endOn(guests).line).toBe(endOn(told(guestRecording(), [{ kind: "session_ended" }]).page).line);
  });
});
