import { describe, expect, test } from "vitest";
import { conversationOn, conversationShown, namingShown } from "./page/src/core/conversation";
import type { AnswerTo } from "./page/src/core/front_desk";
import type { WholePage } from "./page/src/core/held";
import type { MenuRow } from "./page/src/core/place";
import { receiptShown } from "./page/src/core/receipt";
import { pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  aReceipt,
  asking,
  askingForTheMic,
  bookClub,
  bubbleOf,
  conversationOf,
  coveredOn,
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
  inSeoul,
  inviteLink,
  inviteOn,
  languagesTold,
  letInAgain,
  memberOn,
  menuOn,
  micLineOn,
  opened,
  progressed,
  putRight,
  readyToRecord,
  recording,
  samsAccount,
  seeAccount,
  seeNobodys,
  seeReceipt,
  settingUpFor,
  signedOut,
  something,
  startOn,
  startUpOn,
  tellingLanguage,
  told,
  wrongOn,
} from "./played_page";

describe("Inviting people", () => {
  test("the Host, from the Front desk's first answer on, and a Guest show the same Invite link", () => {
    const guests = readyToRecord().page;
    const over = told(guests, [{ kind: "session_ended" }]).page;

    expect(inviteOn(hostStarting().page).link).toBeNull();
    for (const page of [hostStartingUp().page, hostJoining().page, hostInSession().page, guests, over]) {
      expect(inviteOn(page)).toMatchObject({
        link: inviteLink,
        over: page === over,
        sends: page === over ? null : inviteLink,
      });
    }
  });

  test("the Host can copy or share the Invite link while the session starts", () => {
    const startingUp = progressed(hostStartingUp().page, settingUpFor("renting", 200, 1)).page;

    const tapped = pageAfter(startingUp, { kind: "copy_link_tapped", link: inviteLink });
    const shared = pageAfter(startingUp, { kind: "share_link_tapped", link: inviteLink });
    const copied = pageAfter(tapped.page, { kind: "link_copied" });
    const settingUp = progressed(copied.page, settingUpFor("setting_up", 200, 10), 10).page;

    expect(tapped.effects).toEqual([{ kind: "copy", text: inviteLink }]);
    expect(shared.effects).toEqual([{ kind: "share", link: inviteLink }]);
    expect(copied.effects).toEqual([{ kind: "later", seconds: 2, happening: { kind: "copied_over" } }]);
    const label = inviteOn(startingUp).copyLabel;
    expect(inviteOn(settingUp).copyLabel).not.toBe(label);
    expect(inviteOn(pageAfter(settingUp, { kind: "copied_over" }).page).copyLabel).toBe(label);
  });

  test("an Invite link the browser can't share is copied instead", () => {
    const starting = hostStartingUp().page;
    const unshared = pageAfter(starting, { kind: "link_not_shared", link: inviteLink });

    expect(unshared).toEqual({ page: starting, effects: [{ kind: "copy", text: inviteLink }] });
  });

  test("a link that couldn't be copied is said on its button for a moment", () => {
    const starting = hostStartingUp().page;
    const failed = pageAfter(starting, { kind: "link_not_copied" });
    const [label, copied] = [starting, pageAfter(starting, { kind: "link_copied" }).page].map(
      (page) => inviteOn(page).copyLabel,
    );

    expect(inviteOn(failed.page).copyLabel).toEqual(something);
    expect([label, copied]).not.toContain(inviteOn(failed.page).copyLabel);
    expect(failed.effects).toEqual([{ kind: "later", seconds: 2, happening: { kind: "copied_over" } }]);
    expect(inviteOn(pageAfter(failed.page, { kind: "copied_over" }).page).copyLabel).toBe(label);
  });
});

describe("Becoming a member", () => {
  const join = { kind: "become_a_member", sign_in: "sign-in-mark-2", guest_key: "guest-key-1" } as const;
  const tap = { kind: "become_member_tapped" } as const;
  const signedInWithGoogle = (page: WholePage) =>
    [
      { kind: "google_signed_in", idToken: "id-token-2" } as const,
      answered({ kind: "sign_in", google_id_token: "id-token-2" }, samsAccount({ sign_in: "sign-in-mark-2" })),
    ].reduce((at, happening) => pageAfter(at, happening).page, page);
  const signedIn = (page: WholePage) => signedInWithGoogle(pageAfter(page, answered(seeNobodys, signedOut)).page);
  const became = { kind: "became_a_member", group: bookClub } as const;

  test("a Guest becomes a Member of the session's Group while it is live", () => {
    const inIt = signedIn(readyToRecord().page);
    const tapped = pageAfter(inIt, tap);
    const joined = pageAfter(tapped.page, answered(join, became)).page;

    expect(memberOn(inIt)).toMatchObject({ note: null, button: { kind: "become_a_member", ready: true } });
    expect(tapped.effects).toEqual([asking(join)]);
    expect(memberOn(tapped.page)).toMatchObject({ note: something, button: { ready: false } });
    expect(memberOn(joined)).toMatchObject({ note: expect.stringContaining("Book club"), button: null });
    expect(memberOn(hostInSession().page)).toBeNull();
  });

  test("a session that has ended offers no Guest to become a Member, and leads every Guest to Start", () => {
    const inIt = signedIn(readyToRecord().page);
    const theEnd = [{ kind: "session_ended" }];
    const wasThere = told(inIt, theEnd).page;
    const whileAsking = told(pageAfter(inIt, tap).page, theEnd).page;
    const opensLate = progressed(signedIn(opened(inviteLink, ["ko-KR"]).page), {
      kind: "session_over",
      was_live: true,
    }).page;
    const why = "A Group can be joined only while its session is live.";
    const answers = [became, { kind: "membership_refused", why }, null] as const;

    for (const answer of answers) {
      expect(pageAfter(whileAsking, answered(join, answer))).toEqual({ page: whileAsking, effects: [] });
    }
    for (const page of [wasThere, whileAsking, opensLate]) {
      expect(memberOn(page)).toBeNull();
      expect(endOn(page)).toEqual({ line: something, receipt: null });
      expect(startOn(pageAfter(page, { kind: "start_another_tapped" }).page)).toMatchObject({ problem: null });
    }
  });

  test("a Guest signed out on another phone may sign in and ask again", () => {
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const out = pageAfter(asked, answered(join, signedOut)).page;

    expect(memberOn(out)).toMatchObject({ note: null, button: { kind: "google", clientId: "client-1" } });
    expect(pageAfter(signedInWithGoogle(out), tap).effects).toEqual([asking(join)]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const why = "A Group can be joined only while its session is live.";
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const refused = pageAfter(asked, answered(join, { kind: "membership_refused", why })).page;
    const again = pageAfter(refused, tap);

    expect(memberOn(refused)).toMatchObject({ note: why, button: { ready: true } });
    expect(again.effects).toEqual([asking(join)]);
    expect(memberOn(pageAfter(again.page, answered(join, null)).page)).toMatchObject({
      note: something,
      button: { ready: true },
    });
  });
});

describe("Low Credits", () => {
  test("the Host's page says so while they are low, and Buy Credits opens them", () => {
    const low = told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page;

    expect(wrongOn(low)).toEqual(["credits"]);
    const buying = putRight(low);
    expect(menuOn(buying.page)).toMatchObject({ out: true, open: "credits" });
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
    expect(menuOn(refused)?.micOn).toBe(false);
    expect(startUpOn(refused, 0)).toBeNull();
    expect(tapped.effects).toMatchObject([{ kind: "record" }]);
    expect(wrongOn(recording(tapped.page).page)).toEqual([]);
  });

  test("a mic that isn't allowed has words of its own, kept through a lost connection, and no other failure has", () => {
    const backIn = (page: WholePage) => told(progressed(dropped(page).page, hostsWayIn).page, [letInAgain]).page;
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
    expect(menuOn(stopped.page)?.micOn).toBe(false);
    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(again.effects).toMatchObject([{ message: { kind: "tapped_to_record", audio_key: "audio-key-1", at: 90 } }]);
    expect([wrongOn(again.page), menuOn(again.page)?.micOn]).toEqual([[], true]);
  });

  test("a tap on Mic records on this phone, and another lets go of the mic", () => {
    const tapped = pageAfter(readyToRecord().page, { kind: "mic_tapped" });
    const off = pageAfter(recording(tapped.page).page, { kind: "mic_tapped" });

    expect(tapped.effects).toEqual([askingForTheMic]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect([tapped.page, off.page].map((page) => menuOn(page)?.micOn)).toEqual([true, false]);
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
        message: { kind: "tapped_to_record", audio_key: "audio-key-1", rate: 44_100, at: 12.5, name: null },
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
    const marked = (page: WholePage) =>
      conversationShown(conversationOf(page)).feed.map(
        (item) => item.kind === "bubble" && item.bubble.runs[0]?.corrected,
      );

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
      languagesTold(["khm_Khmr"], "changed", "spa_Latn", false),
      languagesTold([], "left", "khm_Khmr", false),
    ]);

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

    const feed = conversationShown(conversationOf(page)).feed;
    expect(feed).toMatchObject([{ bubble: { notTranslated: something } }, { bubble: { notTranslated: null } }]);
  });
});

describe("The Menu", () => {
  const pulledOut = (page: WholePage, ...rows: readonly Exclude<MenuRow, "mic">[]) =>
    rows.reduce<WholePage>(
      (at, row) => pageAfter(at, { kind: "menu_row_tapped", row }).page,
      pageAfter(page, { kind: "menu_pulled", out: true }).page,
    );

  const offering = (...rows: readonly MenuRow[]) => rows.map((name) => expect.objectContaining({ name }));

  test("offers the Host and a Guest what each may do, under the Group's name and how many are here", () => {
    const here = told(hostRecording().page, [languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", false)]);

    expect(menuOn(here.page)).toEqual({
      out: false,
      group: "Book club",
      status: expect.stringContaining("2"),
      speaks: "English",
      micOn: true,
      micAsks: null,
      rows: offering("language", "mic", "invite", "credits", "end"),
      open: null,
    });
    expect(menuOn(guestRecording())?.rows).toEqual(offering("language", "mic", "invite", "member"));
  });

  test("only a session that has been joined has one, until it ends", () => {
    const out = pulledOut(hostRecording().page);
    const over = told(out, [{ kind: "session_ended" }]).page;

    expect(menuOn(hostInSession().page)).toBeNull();
    expect(menuOn(guestChoosing().page)).toBeNull();
    expect(menuOn(over)).toBeNull();
    expect(pageAfter(over, { kind: "menu_pulled", out: false })).toEqual({ page: over, effects: [] });
  });

  test("the conversation is covered while the Menu is out or a Voice is being named, until the veil is tapped", () => {
    const talking = told(hostRecording().page, [bubbleOf(4, 2, ["네"])]).page;
    const naming = pageAfter(talking, { kind: "circle_tapped", bubble: 4 }).page;
    const covered = [naming, pulledOut(talking)];
    const tapped = covered.map((page) => pageAfter(page, { kind: "veil_tapped" }).page);

    expect(covered.map(coveredOn)).toEqual([true, true]);
    expect([talking, ...tapped].map(coveredOn)).toEqual([false, false, false]);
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
  const showingVoice2 = () =>
    told(readyToRecord().page, [bubbleOf(4, 2, ["네"], ["좋아요"]), bubbleOf(5, null, ["음"])]).page;
  const naming = () => pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 4 }).page;
  function cardOn(page: WholePage) {
    const card = namingShown(page.place);
    return card === null ? null : { said: card.said, name: card.name, remember: card.remember };
  }

  test("a Voice's circle opens a card on what it said, and Save tells the session its name", () => {
    const saved = pageAfter(naming(), { kind: "name_saved", name: " Mina " });
    const named = told(saved.page, [{ kind: "voice_named", voice: 2, name: "Mina" }]).page;

    expect(cardOn(naming())).toEqual({ said: "네 좋아요", name: "", remember: false });
    expect(cardOn(saved.page)).toBeNull();
    expect(saved.effects).toEqual([
      {
        kind: "tell_session",
        connection: "text",
        message: { kind: "name_voice", voice: 2, name: "Mina", remember: false },
      },
    ]);
    expect(conversationShown(conversationOf(named)).feed[0]).toMatchObject({ bubble: { voice: { name: "Mina" } } });
    expect(cardOn(pageAfter(named, { kind: "circle_tapped", bubble: 4 }).page)?.name).toBe("Mina");
    expect(cardOn(pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 5 }).page)).toBeNull();
  });

  test("a Voice is remembered only when that is switched on, which it never is as the card opens", () => {
    const on = pageAfter(naming(), { kind: "remember_tapped" }).page;
    const saved = pageAfter(on, { kind: "name_saved", name: "Mina" });
    const openedAgain = pageAfter(saved.page, { kind: "circle_tapped", bubble: 4 }).page;

    expect(cardOn(on)?.remember).toBe(true);
    expect(cardOn(pageAfter(on, { kind: "remember_tapped" }).page)?.remember).toBe(false);
    expect(saved.effects).toMatchObject([{ message: { kind: "name_voice", name: "Mina", remember: true } }]);
    expect(cardOn(openedAgain)?.remember).toBe(false);
  });

  test("shutting the card, saving a blank name or the session ending names no one", () => {
    for (const happening of [{ kind: "veil_tapped" }, { kind: "name_saved", name: "  " }] as const) {
      const shut = pageAfter(naming(), happening);
      expect([cardOn(shut.page), shut.effects]).toEqual([null, []]);
    }
    expect(cardOn(told(naming(), [{ kind: "session_ended" }]).page)).toBeNull();
  });
});

describe("Ending a session", () => {
  const receiptCame = (page: WholePage, receipt: AnswerTo<"see_receipt"> = aReceipt) =>
    pageAfter(page, answered(seeReceipt, receipt));
  const hostsEnded = () => told(hostRecording().page, [{ kind: "session_ended" }]);

  test("the Host ending it is told at once that it is ending, until the Receipt comes", () => {
    const ending = pageAfter(hostRecording().page, { kind: "end_confirmed" });
    const slow = pageAfter(ending.page, { kind: "receipt_slow" }).page;

    expect(ending.effects).toEqual([
      asking(endIt),
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
      { kind: "let_go", connection: "text" },
      { kind: "let_go", connection: "audio" },
      asking(seeReceipt),
      { kind: "later", seconds: 10, happening: { kind: "receipt_slow" } },
    ]);
    const over = receiptCame(slow).page;
    expect(endOn(slow).line).toBe(endOn(ending.page).line);
    expect(endOn(over).line).not.toBe(endOn(slow).line);
  });

  test("every page lets go of an ended session and keeps its conversation, whoever's it is", () => {
    const heard = [bubbleOf(0, 1, ["good", "morning"]), languagesTold(["eng_Latn"], "joined", "eng_Latn", true)];
    const hosts = told(told(hostRecording().page, heard).page, [{ kind: "session_ended" }]);
    const guests = told(told(guestRecording(), heard).page, [{ kind: "session_ended" }]);

    for (const { page, effects } of [hosts, guests]) {
      expect(effects).toContainEqual({ kind: "let_go", connection: "text" });
      expect(effects).toContainEqual({ kind: "let_go", connection: "audio" });
      expect(feedOf(conversationOn(page.place))).toEqual(["good morning"]);
    }
  });

  test("the Host's page says the Receipt is being prepared, or is slow, until it comes", () => {
    const over = hostsEnded();
    const notYet = receiptCame(over.page, { kind: "no_receipt_yet" });
    const unreached = pageAfter(notYet.page, answered(seeReceipt, null));
    const slow = pageAfter(unreached.page, { kind: "receipt_slow" }).page;
    const kept = receiptCame(slow);

    expect(over.effects).toContainEqual(asking(seeReceipt));
    expect(notYet.effects).toEqual([asking(seeReceipt, 0.5)]);
    expect(unreached.effects).toEqual([asking(seeReceipt, 2)]);
    expect(endOn(unreached.page).receipt).toMatchObject({ stage: "preparing" });
    expect(endOn(slow).receipt).toMatchObject({ stage: "slow" });
    expect(kept.effects.filter(({ kind }) => kind === "ask_front_desk")).toEqual([]);
    expect(endOn(kept.page).receipt).toMatchObject({ stage: "come", came: aReceipt });
    expect(endOn(kept.page, false).receipt).toMatchObject({ stage: "preparing" });
    const ranOut = receiptCame(over.page, { ...aReceipt, out_of_credits: true }).page;
    expect(endOn(ranOut).receipt).toMatchObject({ stage: "come" });
    expect(endOn(ranOut).receipt?.says).not.toBe(endOn(kept.page).receipt?.says);
  });

  test("Start another session goes to Start, which waits until the last session is known to be over", () => {
    const kept = pageAfter(receiptCame(hostsEnded().page).page, { kind: "start_another_tapped" });
    const early = pageAfter(hostsEnded().page, { kind: "start_another_tapped" });

    expect(startOn(kept.page)).toMatchObject({ problem: null, button: { ready: true } });
    expect(early.effects).toEqual([asking(endIt)]);
    expect(startOn(early.page)).toMatchObject({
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
    expect(receiptShown({ ...aReceipt, ended_at: "2026-12-18T15:30:00+00:00" }, inSeoul).when).toBe(
      "12/18/2026, 12:00 PM – 12:30 AM",
    );
  });
});
