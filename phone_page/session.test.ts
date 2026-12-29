import { describe, expect, test } from "vitest";
import type { AnswerTo } from "./page/src/core/front_desk";
import type { MenuRow } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { menuShown } from "./page/src/core/menu";
import { receiptShown } from "./page/src/core/receipt";
import { coveredShown } from "./page/src/core/session";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import {
  answered,
  aReceipt,
  asking,
  askingAfter,
  askingForTheMic,
  askOf,
  bubbleOf,
  caughtUp,
  conversationOn,
  doneWithBytes,
  dropped,
  endIt,
  endOn,
  feedOf,
  guestChoosing,
  guestRecording,
  hostInSession,
  hostJoining,
  hostRecording,
  hostStarting,
  hostStartingUp,
  hostsWayIn,
  INVITE_LINK,
  inSeoul,
  inviteOn,
  KOREAN,
  letInAgain,
  micLineOn,
  oncePreparingRead,
  pageAfter,
  progressed,
  putRight,
  readyToRecord,
  receiptLineOn,
  receiptOf,
  recording,
  saidBy,
  seeAccount,
  seeReceipt,
  settingUpFor,
  something,
  tellingLanguage,
  told,
  turn,
  wrongOn,
} from "./played_page";

const micOn = (page: PageHeld) => {
  const mic = menuShown(page)?.mic;
  return mic?.kind === "switch" && mic.on;
};

describe("Inviting people", () => {
  test("the Host, from the Front desk's first answer on, and a Guest show the same Invite link", () => {
    const guests = readyToRecord().page;
    const over = told(guests, [{ kind: "session_ended" }]).page;

    expect(inviteOn(hostStarting().page)?.link).toBeNull();
    for (const page of [hostStartingUp().page, hostJoining().page, hostInSession().page, guests, over]) {
      expect(inviteOn(page)).toMatchObject({
        kind: page === over ? "over" : "open",
        link: INVITE_LINK,
      });
    }
  });

  test("the Host can copy or share the Invite link while the session starts", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("renting", { expected: 200, elapsed: 1 })).page;

    const tapped = pageAfter(startingUp, { kind: "copy_link_tapped", link: INVITE_LINK });
    const shared = pageAfter(startingUp, { kind: "share_link_tapped", link: INVITE_LINK });
    const copied = pageAfter(tapped.page, { kind: "link_copied" });
    const settingUp = progressed(copied.page, settingUpFor("setting_up", { expected: 200, elapsed: 10 }), 10).page;

    expect(tapped.effects).toEqual([{ kind: "copy", text: INVITE_LINK }]);
    expect(shared.effects).toEqual([{ kind: "share", link: INVITE_LINK }]);
    expect(copied.effects).toEqual([{ kind: "later", seconds: 2, happening: { kind: "copied_over" } }]);
    const label = inviteOn(startingUp)?.copyLabel;
    expect(inviteOn(settingUp)?.copyLabel).not.toBe(label);
    expect(inviteOn(pageAfter(settingUp, { kind: "copied_over" }).page)?.copyLabel).toBe(label);
  });

  test("an Invite link the browser can't share is copied instead", () => {
    const starting = hostStartingUp().page;
    const unshared = pageAfter(starting, { kind: "link_not_shared", link: INVITE_LINK });

    expect(unshared).toEqual({ page: starting, effects: [{ kind: "copy", text: INVITE_LINK }] });
  });

  test("a link that couldn't be copied is said on its button for a moment", () => {
    const starting = hostStartingUp().page;
    const failed = pageAfter(starting, { kind: "link_not_copied" });
    const cantCopy = inviteOn(failed.page)?.copyLabel;
    const [label, copied] = [starting, pageAfter(starting, { kind: "link_copied" }).page].map(
      (page) => inviteOn(page)?.copyLabel,
    );

    expect(cantCopy).toEqual(something);
    expect(cantCopy).not.toBe(label);
    expect(cantCopy).not.toBe(copied);
    expect(failed.effects).toEqual([{ kind: "later", seconds: 2, happening: { kind: "copied_over" } }]);
    expect(inviteOn(pageAfter(failed.page, { kind: "copied_over" }).page)?.copyLabel).toBe(label);
  });
});

describe("Low Credits", () => {
  test("the Host's page says so while they are low, and Buy Credits opens them", () => {
    const low = told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page;

    expect(wrongOn(low)).toEqual(["credits"]);
    const buying = putRight(low);
    expect(menuShown(buying.page)).toMatchObject({ out: true, open: "credits" });
    expect(buying.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(buying.page, { kind: "menu_row_tapped", row: "credits" }).effects).toEqual([]);
    expect(wrongOn(told(low, [{ kind: "hosts_credits", low: false }]).page)).toEqual([]);
  });
});

describe("Recording", () => {
  const failed = (why: "not_allowed" | "failed") =>
    pageAfter(pageAfter(hostInSession().page, { kind: "join_tapped", mic: true }).page, {
      kind: "recorder_failed",
      why,
    }).page;

  test("a phone that refuses the mic offers a button that asks for it again", () => {
    const refused = failed("not_allowed");
    const tapped = putRight(refused);

    expect(wrongOn(refused)).toEqual(["mic"]);
    expect(micOn(refused)).toBe(false);
    expect(startUpShown(refused, 0)).toBeNull();
    expect(tapped.effects).toMatchObject([{ kind: "record" }]);
    expect(wrongOn(recording(tapped.page).page)).toEqual([]);
  });

  test("a mic that isn't allowed has words of its own, kept through a lost connection, and no other failure has", () => {
    const backIn = (page: PageHeld) => told(progressed(dropped(page).page, hostsWayIn).page, [letInAgain]).page;
    const stopped = pageAfter(hostRecording().page, { kind: "recorder_stopped" }).page;
    const notAllowed = micLineOn(failed("not_allowed"));

    expect(micLineOn(backIn(failed("not_allowed")))).toBe(notAllowed);
    for (const page of [failed("failed"), stopped, backIn(hostRecording().page)]) {
      expect(wrongOn(page)).toEqual(["mic"]);
      expect(micLineOn(page)).not.toBe(notAllowed);
    }
  });

  test("a phone that stops the mic, as for a call, ends the Recording and says so, and a tap starts a new one", () => {
    const stopped = pageAfter(hostRecording().page, { kind: "recorder_stopped" });
    const tapped = putRight(stopped.page);
    const again = pageAfter(tapped.page, { kind: "recorder_started", rate: 48_000, at: 90 });

    expect(stopped.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(wrongOn(stopped.page)).toEqual(["mic"]);
    expect(micOn(stopped.page)).toBe(false);
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(again.effects).toMatchObject([{ message: { kind: "tapped_to_record", audio_key: "audio-key-1", at: 90 } }]);
    expect([wrongOn(again.page), micOn(again.page)]).toEqual([[], true]);
  });

  test("a tap on Mic records on this phone, and another lets go of the mic", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });
    const off = pageAfter(recording(tapped.page).page, { kind: "mic_tapped" });

    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect([tapped.page, off.page].map(micOn)).toEqual([true, false]);
  });

  test("the session is told the Phone's rate and clock first, then hears each stretch", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });

    const started = pageAfter(tapped.page, { kind: "recorder_started", rate: 44_100, at: 12.5 });
    const first = pageAfter(started.page, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = pageAfter(first.page, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

    expect(started.effects).toEqual([
      {
        kind: "tell_session",
        connection: "audio",
        message: { kind: "tapped_to_record", audio_key: "audio-key-1", rate: 44_100, at: 12.5 },
      },
    ]);
    expect(doneWithBytes(first)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0x00, 0x40, 0x00, 0x00, 0x00, 0xe0] },
    ]);
    expect(doneWithBytes(second)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0x00, 0x00, 0x00, 0x20] },
    ]);
  });
});

describe("The Menu", () => {
  const pulledOut = (page: PageHeld, ...rows: readonly Exclude<MenuRow, "mic">[]) =>
    rows.reduce<PageHeld>(
      (at, row) => pageAfter(at, { kind: "menu_row_tapped", row }).page,
      pageAfter(page, { kind: "menu_pulled", out: true }).page,
    );

  const offering = (...rows: readonly MenuRow[]) => rows.map((name) => expect.objectContaining({ name }));

  test("offers the Host and a Guest what each may do, under the Group's name and how many are here", () => {
    const here = told(hostRecording().page, [{ kind: "people_here", count: 2 }]);

    expect(menuShown(here.page)).toEqual({
      out: false,
      group: "Book club",
      status: expect.stringContaining("2"),
      speaks: "English",
      mic: { kind: "switch", on: true },
      rows: offering("language", "mic", "invite", "credits", "end"),
      open: null,
    });
    expect(menuShown(guestRecording())?.rows).toEqual(offering("language", "mic", "invite", "member"));
  });

  test("only a session that has been joined has one, until it ends", () => {
    const out = pulledOut(hostRecording().page);
    const over = told(out, [{ kind: "session_ended" }]).page;

    expect(menuShown(hostInSession().page)).toBeNull();
    expect(menuShown(guestChoosing().page)).toBeNull();
    expect(menuShown(over)).toBeNull();
  });

  test("the conversation is covered while the Menu is out or a Voice is being named, until the veil is tapped", () => {
    const talking = told(hostRecording().page, [caughtUp, bubbleOf({ id: 4, caption: "네" }), saidBy(2, 4)]).page;
    const naming = pageAfter(talking, { kind: "circle_tapped", bubble: turn(4) }).page;
    const covered = [naming, pulledOut(talking)];
    const tapped = covered.map((page) => pageAfter(page, { kind: "veil_tapped" }).page);

    expect(covered.map(coveredShown)).toEqual([true, true]);
    expect([talking, ...tapped].map(coveredShown)).toEqual([false, false, false]);
  });

  test("a row opens in place of the last, and shuts when tapped again or a language is chosen in it", () => {
    const host = hostRecording().page;
    const chosen = pageAfter(pulledOut(host, "language"), { kind: "speaks_chosen", language: KOREAN });

    expect(menuShown(pulledOut(host, "credits", "end"))).toMatchObject({ out: true, open: "end" });
    expect(menuShown(pulledOut(host, "end", "end"))?.open).toBeNull();
    expect(menuShown(chosen.page)).toMatchObject({ out: true, open: null, speaks: "한국어" });
    expect(chosen.effects).toEqual([tellingLanguage(KOREAN)]);
  });
});

describe("Ending a session", () => {
  const receiptCame = (page: PageHeld, receipt: AnswerTo<"see_receipt"> = aReceipt) =>
    pageAfter(page, answered(seeReceipt, receipt));
  const hostsEnded = () => told(hostRecording().page, [{ kind: "session_ended" }]);

  test("the Host ending it is told at once that it is ending, until the Receipt comes", () => {
    const ending = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const slow = pageAfter(oncePreparingRead(ending.page), { kind: "receipt_slow" }).page;

    expect(ending.effects).toEqual([
      asking(endIt),
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
      asking(seeReceipt),
      { kind: "later", seconds: 1.5, happening: { kind: "preparing_read" } },
      { kind: "later", seconds: 10, happening: { kind: "receipt_slow" } },
      { kind: "let_go", connection: "audio" },
      { kind: "let_go", connection: "text" },
    ]);
    const over = receiptCame(slow).page;
    expect(endOn(slow).line).toBe(endOn(ending.page).line);
    expect(endOn(over).line).not.toBe(endOn(slow).line);
  });

  test("every page lets go of an ended session and keeps its conversation, whoever's it is", () => {
    const heard = [bubbleOf({ id: 0, caption: "good morning" }), caughtUp];
    const hosts = told(told(hostRecording().page, heard).page, [{ kind: "session_ended" }]);
    const guests = told(told(guestRecording(), heard).page, [{ kind: "session_ended" }]);

    for (const { page, effects } of [hosts, guests]) {
      expect(effects).toContainEqual({ kind: "let_go", connection: "text" });
      expect(effects).toContainEqual({ kind: "let_go", connection: "audio" });
      expect(feedOf(conversationOn(page))).toEqual(["good morning"]);
    }
  });

  test("the Host's page says the Receipt is being prepared, or is slow, until it comes", () => {
    const over = hostsEnded();
    const early = receiptCame(over.page).page;
    const notYet = receiptCame(over.page, { kind: "no_receipt_yet" });
    const unreached = pageAfter(notYet.page, answered(seeReceipt, null));
    const slow = pageAfter(oncePreparingRead(unreached.page), { kind: "receipt_slow" }).page;
    const kept = receiptCame(slow);

    expect(over.effects).toContainEqual(asking(seeReceipt));
    expect(notYet.effects).toEqual([askingAfter(0.5, seeReceipt)]);
    expect(unreached.effects).toEqual([askingAfter(2, seeReceipt)]);
    expect(receiptLineOn(unreached.page)).toMatchObject({ stage: "preparing" });
    expect(receiptLineOn(slow)).toMatchObject({ stage: "slow" });
    expect(kept.effects.filter(({ kind }) => kind === "ask_front_desk")).toEqual([]);
    expect(receiptLineOn(kept.page)).toMatchObject({ kind: "here" });
    expect(endOn(kept.page)).toMatchObject({ kind: "hosts", come: aReceipt });
    expect(receiptLineOn(early)).toMatchObject({ stage: "preparing" });
    expect(receiptLineOn(oncePreparingRead(early))).toMatchObject({ kind: "here" });
    const ranOut = receiptCame(oncePreparingRead(over.page), { ...aReceipt, out_of_credits: true }).page;
    expect(receiptLineOn(ranOut)).toMatchObject({ kind: "here" });
    expect(receiptLineOn(ranOut)?.says).not.toBe(receiptLineOn(kept.page)?.says);
  });

  test("Start another session goes to Start, which waits until the last session is known to be over", () => {
    const kept = pageAfter(receiptCame(hostsEnded().page).page, { kind: "start_another_tapped" });
    const early = pageAfter(hostsEnded().page, { kind: "start_another_tapped" });

    expect(startShown(kept.page)).toMatchObject({ problem: null, button: { ready: true } });
    expect(early.effects).toEqual([asking(endIt)]);
    expect(startShown(early.page)).toMatchObject({
      problem: something,
      button: { ready: false },
    });
    expect(receiptCame(early.page, { kind: "no_receipt_yet" }).effects).toEqual([]);
  });

  test("a Receipt says when the session was in the phone's own time zone", () => {
    expect(receiptShown(aReceipt, inSeoul)).toMatchObject({
      when: "12/18/2026, 12:00 – 1:16 PM",
      startUp: expect.stringContaining("2 min"),
      session: expect.stringContaining("74 min"),
      tokensIn: "6,000,000",
      tokensOut: "460,000",
    });
    expect(receiptShown(receiptOf({ ...aReceipt, ended_at: "2026-12-18T15:30:00+00:00" }), inSeoul).when).toBe(
      "12/18/2026, 12:00 PM – 12:30 AM",
    );
  });
});

describe("Another session's receipt", () => {
  test("a receipt of an earlier session, come late, isn't shown as this one's", () => {
    const { page } = told(hostRecording().page, [{ kind: "session_ended" }]);
    const earlier = askOf("see_receipt", { host_key: "host-key-0" });

    const late = pageAfter(page, answered(earlier, aReceipt));

    expect(late.effects).toEqual([]);
    expect(receiptLineOn(oncePreparingRead(late.page))).toMatchObject({ kind: "waits" });
  });
});
