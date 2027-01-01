import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { pageShown } from "./page/src/core/joining";
import { keeping } from "./page/src/core/kept";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  aReceipt,
  asking,
  askingForTheMic,
  earlyGuest,
  endIt,
  endOn,
  everyRoomBusy,
  FRONT_DESK,
  followAsGuest,
  followAsHost,
  GUEST_KEY,
  guestsWayIn,
  HOST_KEY,
  hostJoining,
  hostRecording,
  hostStarting,
  hostStartingUp,
  hostsWayIn,
  INVITE_LINK,
  invitedOn,
  isOver,
  letIn,
  NEXT_HOST_KEY,
  onceWaited,
  opened,
  openedAgain,
  progressed,
  SAMS_SIGN_IN,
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
  yours,
} from "./played_page";

describe("Cancelling a start", () => {
  test("cancelling a start goes back to Start, and stops the start and its billing", () => {
    const startingUp = progressed(
      hostStartingUp().page,
      settingUpFor("setting_up", { expected: 180, elapsed: 10 }),
      10,
    ).page;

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
    const another = pageAfter(heard, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 9 }).page;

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
    const reopened = samsPage(["en-GB"], { key: HOST_KEY });
    const live = progressed(reopened, hostsWayIn).page;
    const waited = progressed(
      progressed(reopened, settingUpFor("setting_up", { expected: 180, elapsed: 50 }), 50).page,
      hostsWayIn,
    ).page;

    expect(startUpShown(live, 60)).toMatchObject({ kind: "filling", cancellable: false });
    expect(startUpShown(waited, 60)).toMatchObject({ kind: "filling", cancellable: true });
  });
});

describe("Finding a start again", () => {
  test("a start whose answer is lost is found again, or Start says it never began", () => {
    const lost = startAnswered(hostStarting().page, null);
    const found = progressed(lost.page, settingUpFor("renting", { expected: 180, elapsed: 5 }), 5).page;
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
    const found = progressed(signedIn, settingUpFor("renting", { expected: 180, elapsed: 5 }), 5).page;

    expect(reopened.effects).toContainEqual(asking(followAsHost));
    expect(startUpShown(found, 5)).toMatchObject({ kind: "filling", cancellable: true });
    expect(pageAfter(found, { kind: "cancel_tapped" }).effects).toEqual([asking(endIt)]);
    expect(startShown(progressed(signedIn, isOver).page)).toMatchObject({ problem: null, button: { ready: true } });
  });

  test("a session told as failed or over isn't told again as the page is opened again, and one still going is found", () => {
    const starting = hostStarting();
    const begun = startAnswered(starting.page, yours(true));
    const failed = progressed(begun.page, { kind: "start_failed", why: "Starting a session needs $0.14 of Credits." });
    const busy = startAnswered(starting.page, everyRoomBusy);
    const ended = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const receiptCame = pageAfter(ended.page, answered(seeReceipt, aReceipt));
    const joined = startAnswered(starting.page, yours(false));
    const guests = told(progressed(joined.page, guestsWayIn).page, [letIn, { kind: "session_ended" }]);
    const another = pageAfter(samsPage(), { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 });
    const followed = (...steps: readonly PageStep[]) =>
      openedAgain(FRONT_DESK, starting, ...steps).effects.flatMap((effect) =>
        effect.kind === "ask_front_desk" && effect.asked.kind === "follow_start" ? [effect.asked.key] : [],
      );

    expect(startShown(failed.page).problem).toEqual(something);
    expect(startShown(openedAgain(FRONT_DESK, starting, begun, failed).page).problem).toBeNull();
    expect([followed(begun, failed), followed(busy), followed(joined, guests)]).toEqual([[], [], []]);
    expect([followed(begun, ended), followed(begun, ended, receiptCame)]).toEqual([[HOST_KEY], []]);
    expect(followed(begun, another, failed)).toEqual([NEXT_HOST_KEY]);
  });
});

describe("The Front desk silent", () => {
  test("a page opened again says so once it can't find its session for 3 seconds, and a later start doesn't", () => {
    const reopened = opened(FRONT_DESK, ["en-GB"], { signIn: SAMS_SIGN_IN, key: HOST_KEY });
    const signedIn = pageAfter(reopened.page, answered(seeAccount, samsAccount())).page;
    const another = pageAfter(progressed(signedIn, isOver).page, {
      kind: "start_tapped",
      key: NEXT_HOST_KEY,
      at: 2.5,
    }).page;

    expect(reopened.effects).toContainEqual(expect.objectContaining({ kind: "later", seconds: 3 }));
    expect(pageShown(signedIn)).toEqual({ kind: "unanswered", line: null });
    expect(pageShown(onceWaited(signedIn, reopened))).toEqual({ kind: "unanswered", line: something });
    expect(statusOn(onceWaited(another, reopened))).toBe(statusOn(another));
  });

  test("a Receipt is slow only once its own session has been over for 10 seconds", () => {
    const over = told(hostRecording().page, [{ kind: "session_ended" }]);
    const hosting = { ...yours(true), host_key: NEXT_HOST_KEY } as const;
    const atStart = pageAfter(pageAfter(over.page, answered(seeReceipt, aReceipt)).page, { kind: "done_tapped" }).page;
    const another = pageAfter(atStart, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 }).page;
    const startingUp = pageAfter(another, answered({ ...start, host_key: NEXT_HOST_KEY }, hosting)).page;
    const wayIn = { ...hostsWayIn, session: hosting } as const;
    const joining = pageAfter(startingUp, answered({ kind: "follow_start", key: NEXT_HOST_KEY }, wayIn)).page;
    const overToo = told(joining, [letIn, { kind: "session_ended" }]);

    expect(endOn(onceWaited(overToo.page, over)).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(onceWaited(overToo.page, overToo)).receipt).toMatchObject({ stage: "slow" });
  });
});

describe("How far a start has got", () => {
  test("every stage of a start says the same", () => {
    const stages = [
      hostStarting().page,
      progressed(hostStartingUp().page, settingUpFor("renting", { expected: 180, elapsed: 5 }), 5).page,
      progressed(hostStartingUp().page, settingUpFor("setting_up", { expected: 180, elapsed: 50 }), 50).page,
      hostJoining().page,
    ];

    expect(new Set(stages.map((page) => statusOn(page))).size).toBe(1);
  });

  test("how far a start has got never goes back", () => {
    const filledOn = (page: PageHeld, at: number) => {
      const shown = startUpShown(page, at);
      return shown?.kind === "filling" ? shown.filled : Number.NaN;
    };
    const tapped = hostStartingUp().page;
    const slower = progressed(tapped, settingUpFor("renting", { expected: 600, elapsed: 1 }), 60).page;
    const quicker = progressed(slower, settingUpFor("setting_up", { expected: 90, elapsed: 2 }), 62).page;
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
    const waiting = pageAfter(early.page, { kind: "join_tapped" });
    const settingUp = progressed(
      waiting.page,
      settingUpFor("setting_up", { expected: 200, elapsed: 10, hosting: false }),
      10,
    );
    const sentIn = progressed(settingUp.page, guestsWayIn, 20);
    const ready = told(sentIn.page, [letIn]);
    const tapped = pageAfter(ready.page, { kind: "join_tapped" });

    expect(invitedOn(early.page)).toMatchObject({ group: "Book club", speaks: "한국어", ready: true });
    expect(startUpShown(early.page, 1)).toBeNull();
    expect(early.effects).toEqual([asking(followAsGuest, 2)]);
    expect(waiting.effects).toEqual([]);
    for (const page of [waiting.page, settingUp.page, sentIn.page]) {
      expect(startUpShown(page, 20)).toMatchObject({ kind: "filling", cancellable: false });
    }
    expect(startUpShown(ready.page, 30)).toMatchObject({ kind: "ready" });
    expect(tapped.effects).toEqual([tellingLanguage("kor_Hang"), askingForTheMic]);
    expect(startUpShown(tapped.page, 30)).toBeNull();
  });

  test("who tapped Start session for a Group already starting one waits at once, and can't cancel it", () => {
    const joined = startAnswered(hostStarting().page, yours(false));

    expect(joined.effects).toContainEqual(keeping({ key: GUEST_KEY }));
    expect(startUpShown(joined.page, 0)).toMatchObject({ kind: "filling", cancellable: false });
  });

  test("whose Host ends the session while it starts, or whose start fails, is told which", () => {
    const early = earlyGuest().page;
    const waiting = pageAfter(early, { kind: "join_tapped" }).page;

    const over = [early, waiting].map((page) => progressed(page, isOver).page);
    const couldNotStart = progressed(waiting, { kind: "start_failed", why: "No GPU available." }).page;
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
