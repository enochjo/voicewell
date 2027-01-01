import { describe, expect, test } from "vitest";
import type { AnswerTo } from "./page/src/core/front_desk";
import type { PageHeld } from "./page/src/core/held";
import { inviteShown } from "./page/src/core/invitation";
import { menuShown } from "./page/src/core/menu";
import type { MenuRow, OpeningRow } from "./page/src/core/place";
import { receiptShown } from "./page/src/core/receipt";
import { startShown } from "./page/src/core/start";
import { startUpShown } from "./page/src/core/start_up";
import { pageAfter } from "./page/src/core/whole_page";
import {
  AUDIO_KEY,
  answered,
  aReceipt,
  asking,
  askingForTheMic,
  bubbleOf,
  caughtUp,
  conversationOn,
  coveredOn,
  doneWithBytes,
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
  INVITE_LINK,
  inSeoul,
  linesOn,
  NEXT_HOST_KEY,
  onceWaited,
  progressed,
  putRight,
  readyToRecord,
  recording,
  saidBy,
  samsAccount,
  seeAccount,
  seeReceipt,
  settingUpFor,
  signedOut,
  something,
  tellingLanguage,
  told,
  turn,
  wrongOn,
} from "./played_page";

const offering = (...rows: readonly MenuRow[]) => rows.map((name) => expect.objectContaining({ name }));

describe("Inviting people", () => {
  test("the Host, from the Front desk's first answer on, and a Guest show the same Invite link", () => {
    const guests = readyToRecord().page;
    const over = told(guests, [{ kind: "session_ended" }]).page;

    expect(inviteShown(hostStarting().page).link).toBeNull();
    for (const page of [hostStartingUp().page, hostJoining().page, hostInSession().page, guests, over]) {
      expect(inviteShown(page)).toMatchObject({
        link: INVITE_LINK,
        over: page === over,
        sends: page === over ? null : INVITE_LINK,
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
    expect(copied.effects).toMatchObject([{ kind: "later", seconds: 2 }]);
    const label = inviteShown(startingUp).copyLabel;
    expect(inviteShown(settingUp).copyLabel).not.toBe(label);
    expect(inviteShown(onceWaited(settingUp, copied)).copyLabel).toBe(label);
  });

  test("an Invite link the browser can't share is copied instead", () => {
    const starting = hostStartingUp().page;
    const unshared = pageAfter(starting, { kind: "link_not_shared", link: INVITE_LINK });

    expect(unshared).toEqual({ page: starting, effects: [{ kind: "copy", text: INVITE_LINK }] });
  });

  test("a link that couldn't be copied is said on its button for a moment", () => {
    const starting = hostStartingUp().page;
    const failed = pageAfter(starting, { kind: "link_not_copied" });
    const [label, copied] = [starting, pageAfter(starting, { kind: "link_copied" }).page].map(
      (page) => inviteShown(page).copyLabel,
    );

    expect(inviteShown(failed.page).copyLabel).toEqual(something);
    expect([label, copied]).not.toContain(inviteShown(failed.page).copyLabel);
    expect(failed.effects).toMatchObject([{ kind: "later", seconds: 2 }]);
    expect(inviteShown(onceWaited(failed.page, failed)).copyLabel).toBe(label);
  });

  test("a link copied twice is said to be copied for as long as if it were copied once", () => {
    const starting = hostStartingUp().page;
    const copied = pageAfter(starting, { kind: "link_copied" });
    const again = pageAfter(copied.page, { kind: "link_copied" });

    expect(inviteShown(onceWaited(again.page, copied))).toEqual(inviteShown(copied.page));
    expect(inviteShown(onceWaited(again.page, again))).toEqual(inviteShown(starting));
  });
});

describe("Low Credits", () => {
  const buy_offers = [{ kind: "buy_offer", pays: "$6", gets: "$5" }] as const;

  test("a Host who may not buy Credits, or was signed out, is told they are low, with no button that leads nowhere", () => {
    const mayNotBuy = told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page;
    const isOut = pageAfter(mayNotBuy, answered(seeAccount, signedOut)).page;

    for (const low of [mayNotBuy, isOut]) {
      expect(wrongOn(low)).toEqual(["credits"]);
      expect(() => putRight(low)).toThrow();
    }
    expect(menuShown(isOut)?.rows).toEqual([offering("language", "mic", "invite"), offering("end")]);
  });

  test("the Menu always says a Host's Credits, and opens them only for one who may buy more", () => {
    const creditsOn = (page: PageHeld) =>
      menuShown(page)
        ?.rows.flat()
        .find(({ name }) => name === "credits");
    const mayNotBuy = hostRecording().page;
    const mayBuy = pageAfter(mayNotBuy, answered(seeAccount, samsAccount({ buy_offers }))).page;

    expect(creditsOn(mayNotBuy)).toMatchObject({ credits: "$5.25", tapped: null });
    expect(creditsOn(mayBuy)).toMatchObject({
      credits: "$5.25",
      tapped: { kind: "menu_row_tapped", row: "credits" },
      buying: { offers: buy_offers },
    });
  });

  test("the Host's page says so while they are low, and Buy Credits opens them", () => {
    const hosting = told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page;
    const low = pageAfter(hosting, answered(seeAccount, samsAccount({ buy_offers }))).page;

    expect(wrongOn(low)).toEqual(["credits"]);
    const buying = putRight(low);
    expect(menuShown(buying.page)).toMatchObject({ out: true, open: "credits" });
    expect(buying.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(buying.page, { kind: "menu_row_tapped", row: "credits" }).effects).toEqual([]);
    expect(wrongOn(told(low, [{ kind: "hosts_credits", low: false }]).page)).toEqual([]);
  });
});

describe("Recording", () => {
  const refused = () =>
    pageAfter(pageAfter(hostInSession().page, { kind: "join_tapped" }).page, { kind: "recorder_failed" }).page;

  test("a phone that refuses the mic offers only a button that asks for it again", () => {
    const tapped = putRight(refused());

    expect(wrongOn(refused())).toEqual(["mic"]);
    expect(linesOn(refused())).toEqual([null]);
    expect(startUpShown(refused(), 0)).toBeNull();
    expect(tapped.effects).toMatchObject([{ kind: "record" }]);
    expect(wrongOn(recording(tapped.page).page)).toEqual([]);
  });

  test("a phone that stops the mic, as for a call, ends the Recording and offers the mic again, and a tap starts a new one", () => {
    const stopped = pageAfter(hostRecording().page, { kind: "recorder_stopped" });
    const tapped = putRight(stopped.page);
    const again = pageAfter(tapped.page, { kind: "recorder_started", rate: 48_000, at: 90 });

    expect(stopped.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(wrongOn(stopped.page)).toEqual(["mic"]);
    expect(menuShown(stopped.page)?.micOn).toBe(false);
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(again.effects).toMatchObject([{ message: { kind: "tapped_to_record", audio_key: AUDIO_KEY, at: 90 } }]);
    expect([wrongOn(again.page), menuShown(again.page)?.micOn]).toEqual([[], true]);
  });

  test("a tap on Mic records on this phone, and another lets go of the mic", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });
    const off = pageAfter(recording(tapped.page).page, { kind: "mic_tapped" });

    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect([tapped.page, off.page].map((page) => menuShown(page)?.micOn)).toEqual([true, false]);
    expect([tapped.page, off.page].map(wrongOn)).toEqual([[], ["mic"]]);
  });

  test("a tap on Mic while the phone still asks for permission turns it off, and another asks again", () => {
    const asked = pageAfter(guestChoosing().page, { kind: "join_tapped" });
    const off = pageAfter(asked.page, { kind: "mic_tapped" });
    const again = pageAfter(off.page, { kind: "mic_tapped" });

    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(again.effects).toEqual([askingForTheMic]);
    expect([asked, off, again].map(({ page }) => menuShown(page)?.micOn)).toEqual([true, false, true]);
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
        message: { kind: "tapped_to_record", audio_key: AUDIO_KEY, rate: 44_100, at: 12.5 },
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
  const pulledOut = (page: PageHeld, ...rows: readonly OpeningRow[]) =>
    rows.reduce<PageHeld>(
      (at, row) => pageAfter(at, { kind: "menu_row_tapped", row }).page,
      pageAfter(page, { kind: "menu_pulled", out: true }).page,
    );

  test("offers the Host and a Guest what each may do, with End session apart, under the Group's name and how many are here", () => {
    const here = told(hostRecording().page, [{ kind: "people_here", count: 2 }]);

    expect(menuShown(here.page)).toEqual({
      out: false,
      group: "Book club",
      status: expect.stringContaining("2"),
      speaks: "English",
      micOn: true,
      rows: [offering("language", "mic", "invite", "credits"), offering("end")],
      open: null,
    });
    expect(menuShown(guestRecording())?.rows).toEqual([offering("language", "mic", "invite", "member")]);
  });

  test("only a session that has been joined has one, until it ends", () => {
    const out = pulledOut(hostRecording().page);
    const over = told(out, [{ kind: "session_ended" }]).page;

    expect(menuShown(hostInSession().page)).toBeNull();
    expect(menuShown(guestChoosing().page)).toBeNull();
    expect(menuShown(over)).toBeNull();
    expect(pageAfter(over, { kind: "menu_pulled", out: false })).toEqual({ page: over, effects: [] });
  });

  test("the conversation is covered while the Menu is out or a Voice is being named, until the veil is tapped", () => {
    const talking = told(hostRecording().page, [bubbleOf({ id: 4, caption: "네" }), saidBy(2, 4)]).page;
    const naming = pageAfter(talking, { kind: "circle_tapped", bubble: turn(4) }).page;
    const covered = [naming, pulledOut(talking)];
    const tapped = covered.map((page) => pageAfter(page, { kind: "veil_tapped" }).page);

    expect(covered.map(coveredOn)).toEqual([true, true]);
    expect([talking, ...tapped].map(coveredOn)).toEqual([false, false, false]);
  });

  test("a row opens in place of the last, and shuts when tapped again or a language is chosen in it", () => {
    const host = hostRecording().page;
    const chosen = pageAfter(pulledOut(host, "language"), { kind: "speaks_chosen", language: "kor_Hang" });

    expect(menuShown(pulledOut(host, "credits", "end"))).toMatchObject({ out: true, open: "end" });
    expect(menuShown(pulledOut(host, "end", "end"))?.open).toBeNull();
    expect(menuShown(chosen.page)).toMatchObject({ out: true, open: null, speaks: "한국어" });
    expect(chosen.effects).toEqual([tellingLanguage("kor_Hang")]);
  });
});

describe("Ending a session", () => {
  const receiptCame = (page: PageHeld, receipt: AnswerTo<"see_receipt"> = aReceipt) =>
    pageAfter(page, answered(seeReceipt, receipt));
  const hostsEnded = () => told(hostRecording().page, [{ kind: "session_ended" }]);

  test("the Host ending it is told at once that it is ending, until the Receipt comes", () => {
    const ending = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const slow = onceWaited(ending.page, ending);

    expect(ending.effects).toEqual([
      asking(endIt),
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking(seeReceipt),
      expect.objectContaining({ kind: "later", seconds: 10 }),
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
    const notYet = receiptCame(over.page, { kind: "no_receipt_yet" });
    const unreached = pageAfter(notYet.page, answered(seeReceipt, null));
    const slow = onceWaited(unreached.page, over);
    const kept = receiptCame(slow);

    expect(over.effects).toContainEqual(asking(seeReceipt));
    expect(notYet.effects).toEqual([asking(seeReceipt, 0.5)]);
    expect(unreached.effects).toEqual([asking(seeReceipt, 2)]);
    expect(endOn(unreached.page).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(slow).receipt).toMatchObject({ stage: "slow" });
    expect(kept.effects.filter(({ kind }) => kind === "ask_front_desk")).toEqual([]);
    expect(endOn(kept.page).receipt).toMatchObject({ stage: "come", says: null, came: aReceipt });
    expect(endOn(kept.page, false).receipt).toMatchObject({ stage: "preparing" });
    const ranOut = receiptCame(over.page, { ...aReceipt, out_of_credits: true }).page;
    expect(endOn(ranOut).receipt).toMatchObject({ stage: "come", says: something, came: {} });
  });

  test("a Receipt that comes late for an earlier session isn't shown for the one that has just ended", () => {
    const { page } = hostsEnded();
    const earlier = { ...seeReceipt, host_key: NEXT_HOST_KEY };

    expect(pageAfter(page, answered(earlier, aReceipt))).toEqual({ page, effects: [] });
  });

  test("Done goes to Start, which waits until the last session is known to be over", () => {
    const kept = pageAfter(receiptCame(hostsEnded().page).page, { kind: "done_tapped" });
    const early = pageAfter(hostsEnded().page, { kind: "done_tapped" });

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
      when: "12/18/2026, 12:00 PM",
      startUp: expect.stringContaining("2 min"),
      session: expect.stringContaining("74 min"),
      tokensIn: "6,000,000",
      tokensOut: "460,000",
    });
  });
});
