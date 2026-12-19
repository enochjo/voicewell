// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  bubbleLook,
  copyLinkLabel,
  endedShown,
  endSessionLine,
  feedShown,
  groupChoice,
  inviteBubbleShown,
  invitedShown,
  inviteShown,
  listeningLine,
  type Menu,
  type MenuHappening,
  membershipShown,
  menuOpenAt,
  menuRows,
  menuTitle,
  namingCard,
  next,
  nextMenu,
  nextSignIn,
  notTranslatedMark,
  opened,
  type Screen,
  type SignIn,
  type Step,
  signInOpened,
  signInShown,
  speakerColour,
  speakingCue,
  startShown,
  startTapped,
  voiceMark,
  waitingShown,
  wordsShown,
} from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Front desk's answer listing the owner's Groups: the trial Group and a Book club.
const ownersGroups = { kind: "groups", ids: ["trial", "group-2"], names: ["Trial", "Book club"] };

// The trial Group, the one the Host's Start holds.
const trial = { id: "trial", name: "Trial" };

// The Host's page, after tapping Start session for the trial Group when the page's own clock read `at`, waiting for
// the Front desk's answer.
function hostStarting(at = 0) {
  return next(opened(frontDesk, ["en-GB"]).screen, {
    kind: "start_tapped",
    signInMark: "sign-in-mark-1",
    group: trial,
    at,
  });
}

// The Front desk's answer that a start has begun, for a page keeping `mark`, `hosting` it or not: from the first answer
// it carries the Session address and the invite the session's Invite link carries.
function startingAnswer(mark: string, hosting: boolean) {
  return JSON.stringify({
    kind: "starting",
    mark,
    hosting,
    session_address: "https://session.voicewell.test",
    invite: "guest-mark-1",
  });
}

// The Host's page, told by the Front desk its start has begun, keeping the Host mark "host-mark-1".
function hostStartingUp() {
  return next(hostStarting().screen, { kind: "front_desk_answered", text: startingAnswer("host-mark-1", true) });
}

// `screen` told by the Front desk how its start is going, `answer`, as sent, when the page's own clock read `at`.
function progressed(screen: Screen, answer: object, at = 0) {
  return next(screen, { kind: "progress_answered", text: JSON.stringify(answer), at });
}

// The Front desk's answer that its start is at `stage`, expected to take `expected` seconds, `elapsed` of them gone.
function settingUpFor(stage: "getting_a_gpu" | "setting_up", expected: number, elapsed: number) {
  return { kind: stage, expected_seconds: expected, elapsed_seconds: elapsed };
}

// The Front desk's answer that sends the Host's Phone in.
const hostsWayIn = { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" };

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return progressed(hostStartingUp().screen, hostsWayIn);
}

// The Host's page in the session, told it is ready.
function hostInSession() {
  return next(hostJoining().screen, {
    kind: "message_arrived",
    text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
  });
}

// An Invite link, the Front desk's invite in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=guest-mark-1";

// The Front desk's answer that sends a Guest's Phone in, with the session's own invite.
const guestsWayIn = { kind: "guest_way_in", session_address: "https://session.voicewell.test", invite: "invite-1" };

// The session's message that lets a Guest's Phone in.
const guestsPhone = '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}';

// A Guest's page, opened from an Invite link to a running session, sent in by the Front desk, before it is told the
// session is ready.
function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).screen, guestsWayIn);
}

// A Guest's page, told the session is ready, on You're invited.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return next(guestJoining(deviceLanguages).screen, { kind: "message_arrived", text: guestsPhone });
}

// A Guest's page, joined speaking Korean, whose mic was refused as Join started it, so Mic in the menu records.
function readyToRecord() {
  return next(next(guestChoosing().screen, { kind: "join_tapped" }).screen, { kind: "recorder_failed" });
}

// A Bubble message, as sent, with `words` as heard, marked `notTranslated` or not.
function bubbleSent(id: number, words: string, notTranslated = false) {
  return JSON.stringify({
    kind: "bubble",
    id,
    voice: 1,
    translated: [words],
    spoken: [],
    heard: [],
    speaking: false,
    not_translated: notTranslated,
  });
}

// Each Bubble `screen` shows, in the order shown: its Voice, its words in the Target language, and the
// Partial words, not yet translated, shown after them in grey.
function bubblesOn(screen: Screen) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// The session's message sending Bubble `id` of `voice`, its `translated` words then its Partial words, `spoken`.
function bubbleOf(id: number, voice: number, translated: readonly string[], spoken: readonly string[] = []) {
  return { kind: "bubble", id, voice, translated, spoken, heard: [], speaking: false, not_translated: false };
}

// `screen` told each of `messages` in turn, as the session sends them; the last step, with every effect along the way.
function told(screen: Screen, messages: readonly object[]): Step {
  let step: Step = { screen, effects: [] };
  const effects: Step["effects"][number][] = [];
  for (const message of messages) {
    step = next(step.screen, { kind: "message_arrived", text: JSON.stringify(message) });
    effects.push(...step.effects);
  }
  return { screen: step.screen, effects };
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
}

// The menu after each of `happenings` in turn, from closed; the last step.
function menuAfter(...happenings: readonly MenuHappening[]) {
  let menu: Menu = "closed";
  let step = nextMenu(menu, { kind: "menu_tapped" });
  for (const happening of happenings) {
    menu = step.menu;
    step = nextMenu(menu, happening);
  }
  return step;
}

// Fails the test unless `screen` is in a session.
function assertInSession(screen: Screen): asserts screen is Extract<Screen, { readonly kind: "in_session" }> {
  expect(screen.kind).toBe("in_session");
}

// `screen`, failing the test unless it is Start.
function onStart(screen: Screen): Extract<Screen, { readonly kind: "start" }> {
  expect(screen.kind).toBe("start");
  return screen as Extract<Screen, { readonly kind: "start" }>;
}

// Fails the test unless `screen` shows the session has ended.
function assertEnded(screen: Screen): asserts screen is Extract<Screen, { readonly kind: "session_ended" }> {
  expect(screen.kind).toBe("session_ended");
}

// What `step` does, each audio frame it sends written out as its bytes, so the frame is compared byte for byte.
function doneWithBytes(step: Step) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

// One Receipt, as the Front desk sends it.
const aReceipt = {
  date: "Thu 1 Jan",
  computer: "RTX A4000 · $0.25/hour",
  start_up: "1 min",
  session: "9 min",
  computer_cost: "$0.04",
  tokens_in: "0 · $0.10/M",
  tokens_out: "0 · $0.50/M",
  translation_cost: "$0.00",
  total: "$0.04",
  credits_before: "$5.29",
  credits_after: "$5.25",
  out_of_credits: false,
};

// The sign-in of a page signed in as Sam, whose Account holds $5.25 and one Receipt; or signed out.
const signedInAsSam = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
  kind: "sign_in_answered",
  text:
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "history": ' +
    `["1 Jan 2026: a Gift of $5.25"], "receipts": [${JSON.stringify(aReceipt)}], "buy_offers": []}`,
}).signIn;
const signedOut = nextSignIn(signInOpened(null).signIn, {
  kind: "sign_in_answered",
  text: '{"kind": "signed_out", "google_client_id": "client-1"}',
}).signIn;

describe("Joining a session", () => {
  test("the Host's page is in the session, waiting for Start session, when it is told the session is ready", () => {
    const started = hostStarting();
    const sentIn = hostJoining();

    const told = next(sentIn.screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    });

    expect(started.effects).toEqual([
      { kind: "keep_start", kept: JSON.stringify({ group: trial, speaks: "eng_Latn" }) },
      { kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" } },
    ]);
    expect(sentIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
    ]);
    expect(sentIn.screen.kind).not.toBe("in_session");
    // The Host chose "I speak" before starting, so the session is told at once.
    expect(told).toEqual({
      screen: {
        kind: "in_session",
        audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
        hosting: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
        bubbles: [],
        names: new Map(),
        correcting: null,
        justCorrected: new Map(),
        corrections: 0,
        recorder: { kind: "waiting" },
        speaks: "eng_Latn",
        joined: true,
        sourceLanguages: [],
        here: 0,
        notes: [],
        naming: null,
        mark: "host-mark-1",
        inviting: { sessionAddress: "https://session.voicewell.test", invite: "guest-mark-1", copied: false },
        membership: null,
      },
      effects: [
        {
          kind: "tell_session",
          connection: "text",
          message: { kind: "reading_language_chosen", language: "eng_Latn" },
        },
      ],
    });
  });

  test("a page opened from an Invite link asks the Front desk with its invite, then joins with the session's own", () => {
    const invited = opened(inviteLink, ["ko-KR"]);
    const sentIn = guestJoining();

    const told = next(guestChoosing().screen, { kind: "join_tapped" });

    expect(invited.effects).toEqual([{ kind: "ask_progress", after: 0, headers: { "Start-Mark": "guest-mark-1" } }]);
    expect(invited.screen.kind).not.toBe("start");
    expect(sentIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(told.screen).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      hosting: null,
      bubbles: [],
      names: new Map(),
      correcting: null,
      justCorrected: new Map(),
      corrections: 0,
      recorder: { kind: "record_starting" },
      speaks: "kor_Hang",
      joined: true,
      sourceLanguages: [],
      here: 0,
      notes: [],
      naming: null,
      mark: "guest-mark-1",
      inviting: { sessionAddress: "https://session.voicewell.test", invite: "guest-mark-1", copied: false },
      membership: {
        kind: "offered",
        of: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
      },
    });
  });

  test("the Host's page reopened, or its connection dropped, asks with its Host mark and goes back in as Host", () => {
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1");
    const dropped = next(hostInSession().screen, {
      kind: "connection_closed",
      connection: "text",
      closed: "DROPPED",
    });

    const backIn = [progressed(reopened.screen, hostsWayIn), progressed(dropped.screen, hostsWayIn)];
    const ended = progressed(reopened.screen, { kind: "session_gone" });

    expect(reopened.effects).toEqual([{ kind: "ask_progress", after: 0, headers: { "Start-Mark": "host-mark-1" } }]);
    expect(dropped.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "ask_progress", after: 2, headers: { "Start-Mark": "host-mark-1" } },
    ]);
    for (const { effects } of backIn) {
      expect(effects).toEqual([
        { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
      ]);
    }
    expect(ended).toEqual({ screen: { kind: "start", speaks: "eng_Latn", problem: null }, effects: [] });
  });
});

describe("Waiting", () => {
  test("from Start session the page shows the session's Waiting part with each stage's words, never a bare line", () => {
    const startingUp = hostStartingUp().screen;
    const gettingAGpu = progressed(startingUp, settingUpFor("getting_a_gpu", 200, 1), 1).screen;
    const settingUp = progressed(gettingAGpu, settingUpFor("setting_up", 200, 10), 10).screen;

    expect(waitingShown(hostStarting().screen, 0)).toMatchObject({ words: "Finding a computer…", ready: false });
    expect(waitingShown(startingUp, 0)).toMatchObject({ words: "Finding a computer…", ready: false });
    expect(waitingShown(gettingAGpu, 5)).toMatchObject({ words: "Finding a computer…", ready: false });
    expect(waitingShown(settingUp, 70)).toMatchObject({ words: "Setting up…", ready: false });
    // A page reopened with its mark doesn't know it hosts, so shows the bar once the Front desk says how it's going.
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").screen;
    expect(waitingShown(reopened, 0)).toBeNull();
    expect(waitingShown(progressed(reopened, settingUpFor("getting_a_gpu", 200, 1)).screen, 0)).toMatchObject({
      words: "The session is starting…",
      ready: false,
    });
    expect(waitingShown(opened(frontDesk).screen, 0)).toBeNull();
  });

  test("the bar fills from the tap at the pace the Front desk expects, across both stages, never sitting empty", () => {
    // Tapped when the page's clock read 100; until the Front desk says, a start-up is taken to last 3 minutes.
    const starting = hostStarting(100).screen;
    const startingUp = next(starting, {
      kind: "front_desk_answered",
      text: startingAnswer("host-mark-1", true),
    }).screen;
    // The Front desk expects 200 s and rented the GPU 30 s ago, after the tap: the bar keeps the tap as its start.
    const gettingAGpu = progressed(startingUp, settingUpFor("getting_a_gpu", 200, 30), 160).screen;
    const settingUp = progressed(gettingAGpu, settingUpFor("setting_up", 200, 80), 210).screen;

    expect(waitingShown(starting, 145)?.filled).toBeCloseTo(0.25);
    expect(waitingShown(startingUp, 154)?.filled).toBeCloseTo(0.3);
    expect(waitingShown(gettingAGpu, 160)?.filled).toBeCloseTo(0.3);
    expect(waitingShown(gettingAGpu, 180)?.filled).toBeCloseTo(0.4);
    expect(waitingShown(settingUp, 240)?.filled).toBeCloseTo(0.7);
  });

  test("a page reopened while its session starts fills from when the Front desk says the start-up began", () => {
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").screen;
    const told = progressed(reopened, settingUpFor("setting_up", 200, 50), 1000).screen;

    // No bar until told, as the page doesn't yet know whose start it is.
    expect(waitingShown(reopened, 0)).toBeNull();
    expect(waitingShown(told, 1000)?.filled).toBeCloseTo(0.25);
    // Between answers it goes on filling by the page's own clock.
    expect(waitingShown(told, 1050)?.filled).toBeCloseTo(0.5);
  });

  test("a start-up running long keeps the bar creeping toward full, never reaching it until ready", () => {
    // Began when the page's clock read 0, expected to take 200 s.
    const settingUp = progressed(
      opened(frontDesk, ["en-GB"], "host-mark-1").screen,
      settingUpFor("setting_up", 200, 0),
      0,
    ).screen;
    const sentIn = progressed(settingUp, hostsWayIn, 590).screen;
    const filled = (at: number) => waitingShown(settingUp, at)?.filled ?? Number.NaN;

    // On pace until 80%, then slowing: a fifth of the bar is left, and it halves, then thirds, and so on.
    expect(filled(160)).toBeCloseTo(0.8);
    expect(filled(200)).toBeCloseTo(0.9);
    expect(filled(240)).toBeCloseTo(1 - 0.2 / 3);
    expect(filled(600)).toBeCloseTo(1 - 0.2 / 12);
    for (let at = 1; at <= 3600; at += 1) {
      expect(filled(at)).toBeGreaterThan(filled(at - 1));
      expect(filled(at)).toBeLessThan(1);
    }
    expect(filled(10 ** 9)).toBeLessThan(1);
    // Sent in, it goes on creeping from where it was rather than jumping back.
    expect(waitingShown(sentIn, 600)).toEqual({ words: "Setting up…", filled: filled(600), ready: false });
  });

  test("once ready, the bar offers Start session, and tapping it starts recording with no separate Record step", () => {
    const ready = hostInSession().screen;

    const tapped = next(ready, { kind: "record_tapped" });
    const recording = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });
    const micOff = next(recording.screen, { kind: "mic_tapped" });

    expect(waitingShown(ready, 0)).toEqual({ words: "Start session", filled: 1, ready: true });
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
      },
    ]);
    expect(recording.effects).toContainEqual({ kind: "keep_recording", connection: "audio" });
    expect(waitingShown(recording.screen, 0)).toBeNull();
    // Turning the mic off later leaves the session shown, not the bar again.
    expect(waitingShown(micOff.screen, 0)).toBeNull();
  });

  test("a refused mic leaves the session shown, with Mic in the menu to try again", () => {
    const tapped = next(hostInSession().screen, { kind: "record_tapped" });

    const refused = next(tapped.screen, { kind: "recorder_failed" });

    expect(waitingShown(refused.screen, 0)).toBeNull();
    expect(next(refused.screen, { kind: "mic_tapped" }).effects).toMatchObject([{ kind: "record" }]);
  });

  test("End session during the wait asks the Front desk to stop the start-up and shows Ended", () => {
    const startingUp = progressed(hostStartingUp().screen, settingUpFor("setting_up", 180, 10), 10).screen;
    const joining = hostJoining().screen;
    const stopping = { kind: "end_start", after: 0, headers: { "Start-Mark": "host-mark-1" } };
    const ended = {
      kind: "session_ended",
      speaks: "eng_Latn",
      hosted: { receipt: null },
      membership: null,
      notStarted: null,
    };

    const fromStartingUp = next(startingUp, { kind: "end_confirmed" });
    const fromJoining = next(joining, { kind: "end_confirmed" });

    for (const screen of [startingUp, joining, hostInSession().screen]) {
      expect(menuOpenAt(screen, signedOut, "end_session")).toBe("end_session");
      expect(endSessionLine(screen)).toBe(
        "The start-up stops, and so does its billing. Anyone waiting is told the session has ended.",
      );
    }
    for (const screen of [startingUp, joining]) {
      expect(menuRows(screen, signedOut)).toMatchObject({
        session: [{ label: "Invite people" }, { label: "End session", danger: true }],
      });
    }
    expect(endSessionLine(next(hostInSession().screen, { kind: "record_tapped" }).screen)).toBe(
      "Captions stop on every phone.",
    );
    // Ended asks for this session's Receipt, as after a session.
    const askingReceipt = { kind: "ask_receipt", after: 0, headers: stopping.headers };
    expect(fromStartingUp).toEqual({ screen: ended, effects: [stopping, askingReceipt] });
    expect(fromJoining).toEqual({
      screen: ended,
      effects: [{ kind: "let_go", connection: "text" }, stopping, askingReceipt],
    });
    // An answer still on its way about the start stopped changes nothing.
    expect(progressed(fromStartingUp.screen, settingUpFor("setting_up", 180, 10))).toEqual({
      screen: ended,
      effects: [],
    });
    // Not reached, or answered with what it can't read, the Front desk is asked again in 2 seconds, so billing stops.
    expect(next(fromStartingUp.screen, { kind: "start_end_unreached", headers: stopping.headers })).toEqual({
      screen: ended,
      effects: [{ ...stopping, after: 2 }],
    });
    expect(
      next(fromStartingUp.screen, { kind: "start_end_answered", text: "<html>", headers: stopping.headers }).effects,
    ).toEqual([{ ...stopping, after: 2 }]);
    expect(
      next(fromStartingUp.screen, { kind: "start_end_answered", text: '{"kind": "start_ended"}', headers: {} }),
    ).toEqual({ screen: ended, effects: [] });
  });

  test("a Member who joined a session another Member is starting isn't offered End session while waiting", () => {
    const asGuest = next(hostStarting().screen, {
      kind: "front_desk_answered",
      text: startingAnswer("guest-mark-1", false),
    }).screen;
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").screen;

    // Like any Guest, they may invite.
    expect(menuRows(asGuest, signedOut).session.map(({ row }) => row)).toEqual(["invite_people"]);
    expect(menuRows(reopened, signedOut).session).toEqual([]);
    expect(menuRows(hostStarting().screen, signedOut).session).toEqual([]);
  });
});

describe("Inviting people", () => {
  test("the Host's first Bubble is the Invite link, which joins a Guest's page; a Guest has no such Bubble but invites with the same link", () => {
    const hosts = hostInSession().screen;
    const guests = readyToRecord().screen;
    assertInSession(hosts);
    assertInSession(guests);

    const shown = inviteBubbleShown(hosts, "https://voicewell.test/");

    expect(shown).toBe(inviteLink);
    expect(inviteShown(hosts, "https://voicewell.test/")).toBe(inviteLink);
    expect(opened(shown ?? "").effects).toEqual([
      { kind: "ask_progress", after: 0, headers: { "Start-Mark": "guest-mark-1" } },
    ]);
    expect(inviteBubbleShown(guests, "https://voicewell.test/")).toBeNull();
    expect(inviteShown(guests, "https://voicewell.test/")).toBe(inviteLink);
  });

  test("the Host can copy the Invite link during the wait, from the card in the feed and from the menu", () => {
    const startingUp = progressed(hostStartingUp().screen, settingUpFor("getting_a_gpu", 200, 1)).screen;

    const tapped = next(startingUp, { kind: "copy_link_tapped", link: inviteLink });
    const copied = next(tapped.screen, { kind: "link_copied" });
    // Still copied as the session gets ready.
    const settingUp = progressed(copied.screen, settingUpFor("setting_up", 200, 10), 10).screen;
    const over = next(settingUp, { kind: "copied_over" });

    for (const screen of [hostStartingUp().screen, startingUp, hostJoining().screen]) {
      expect(inviteBubbleShown(screen, frontDesk)).toBe(inviteLink);
      expect(inviteShown(screen, frontDesk)).toBe(inviteLink);
      expect(menuOpenAt(screen, signedOut, "invite_people")).toBe("invite_people");
      expect(copyLinkLabel(screen)).toBe("Copy link");
    }
    expect(tapped.effects).toEqual([{ kind: "copy", text: inviteLink }]);
    expect(copied.effects).toEqual([{ kind: "copied_for", seconds: 2 }]);
    expect(copyLinkLabel(settingUp)).toBe("Copied");
    expect(copyLinkLabel(over.screen)).toBe("Copy link");
    // Nothing to invite to before the Front desk has answered the start.
    expect(inviteShown(hostStarting().screen, frontDesk)).toBeNull();
  });

  test("a Host's page reopened once ready invites with the session's own invite, which the Front desk lets in too", () => {
    const reopened = progressed(opened(frontDesk, ["en-GB"], "host-mark-1").screen, hostsWayIn).screen;
    const hosts = next(reopened, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    }).screen;

    expect(inviteShown(hosts, frontDesk)).toBe(
      "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1",
    );
  });
});

describe("An early Guest", () => {
  test("waits on the bar saying the session is starting, then joins with one tap that starts the mic", () => {
    const invited = opened(inviteLink, ["ko-KR"]);
    const gettingAGpu = progressed(invited.screen, settingUpFor("getting_a_gpu", 200, 1), 1);
    const settingUp = progressed(gettingAGpu.screen, settingUpFor("setting_up", 200, 10), 10);
    const sentIn = progressed(settingUp.screen, guestsWayIn, 20);
    const ready = next(sentIn.screen, { kind: "message_arrived", text: guestsPhone });

    const tapped = next(ready.screen, { kind: "record_tapped" });

    // Before the Front desk says the session isn't ready, the page shows nothing rather than a bar that may vanish.
    expect(waitingShown(invited.screen, 0)).toBeNull();
    for (const screen of [gettingAGpu.screen, settingUp.screen, sentIn.screen]) {
      expect(waitingShown(screen, 20)).toMatchObject({ words: "The session is starting…", ready: false });
      expect(menuRows(screen, signedOut).session.map(({ row }) => row)).toEqual(["invite_people"]);
      expect(inviteShown(screen, frontDesk)).toBe(inviteLink);
      expect(inviteBubbleShown(screen, frontDesk)).toBeNull();
    }
    expect(gettingAGpu.effects).toEqual([
      { kind: "ask_progress", after: 2, headers: { "Start-Mark": "guest-mark-1" } },
    ]);
    assertInSession(ready.screen);
    expect(waitingShown(ready.screen, 30)).toEqual({ words: "Join", filled: 1, ready: true });
    expect(invitedShown(ready.screen)).toBeNull();
    expect(tapped.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "kor_Hang" } },
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    assertInSession(tapped.screen);
    expect(tapped.screen.joined).toBe(true);
    expect(waitingShown(tapped.screen, 30)).toBeNull();
  });

  test("whose Host ends the session while it starts sees Ended, saying the Host ended it before it started", () => {
    const waiting = progressed(opened(inviteLink, ["ko-KR"]).screen, settingUpFor("getting_a_gpu", 200, 1)).screen;

    const gone = progressed(waiting, { kind: "session_gone" });

    expect(gone).toEqual({
      screen: { kind: "session_ended", speaks: "kor_Hang", hosted: null, membership: null, notStarted: "ended" },
      effects: [],
    });
    assertEnded(gone.screen);
    expect(endedShown(gone.screen)).toEqual({
      kind: "guest",
      title: "This session has ended.",
      line: "The Host ended it before it started.",
      becomeMember: false,
    });
    // A link to a session already ended says only that it has ended.
    const late = progressed(opened(inviteLink, ["ko-KR"]).screen, { kind: "session_gone" }).screen;
    assertEnded(late);
    expect(endedShown(late)).toMatchObject({ title: "This session has ended.", line: null });
  });

  test("whose Host's start fails sees Ended, saying the session couldn't start", () => {
    const waiting = progressed(opened(inviteLink, ["ko-KR"]).screen, settingUpFor("getting_a_gpu", 200, 1)).screen;

    const failed = progressed(waiting, { kind: "start_failed", why: "No GPU is free right now." });

    expect(failed).toEqual({
      screen: { kind: "session_ended", speaks: "kor_Hang", hosted: null, membership: null, notStarted: "failed" },
      effects: [],
    });
    assertEnded(failed.screen);
    expect(endedShown(failed.screen)).toEqual({
      kind: "guest",
      title: "This session has ended.",
      line: "The session couldn't start. The Host can try again.",
      becomeMember: false,
    });
  });
});

describe("You're invited", () => {
  test("a Guest arriving to a running session sees You're invited, with I speak in the phone's language, and Join", () => {
    const sentIn = guestJoining(["ko-KR"]);
    const invited = guestChoosing(["ko-KR"]).screen;
    assertInSession(invited);

    const changed = next(invited, { kind: "speaks_chosen", language: "eng_Latn" }).screen;
    const joined = next(changed, { kind: "join_tapped" });

    // No start-up bar flashes on the way in to a session already running.
    expect(waitingShown(sentIn.screen, 0)).toBeNull();
    expect(waitingShown(invited, 0)).toBeNull();
    expect(invitedShown(invited)).toEqual({
      title: "You're invited",
      line: "The session is on. Choose the language you read, then join.",
      speaks: "한국어",
      join: "Join",
    });
    assertInSession(changed);
    expect(invitedShown(changed)).toMatchObject({ speaks: "English" });
    // Join is the one tap: it joins and starts the mic.
    expect(joined.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    assertInSession(joined.screen);
    expect(invitedShown(joined.screen)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read starts with no I speak, and Join waits for one", () => {
    const invited = guestChoosing(["xx-XX"]).screen;
    assertInSession(invited);

    expect(invitedShown(invited)).toMatchObject({ speaks: null });
    expect(next(invited, { kind: "join_tapped" })).toEqual({ screen: invited, effects: [] });
  });
});

describe("The menu", () => {
  const accountRows = ["Credits", "Buy Credits", "Receipts", "Refund", "Sign out", "Delete Account"];

  // What the menu on `screen` offers, signed in as `signIn`: the session's rows, the Account's, by their labels, and
  // the calm line it shows when it offers none.
  function rowsOn(screen: Screen, signIn: SignIn) {
    const shown = menuRows(screen, signIn);
    return {
      session: shown.session.map(({ label }) => label),
      account: shown.account.map(({ label }) => label),
      calm: shown.calm,
    };
  }

  test("in a session the session's rows come first, the Host's and a Guest's, and the Account's under them once signed in", () => {
    const hosts = hostInSession().screen;
    const guests = readyToRecord().screen;

    expect(rowsOn(hosts, signedInAsSam)).toEqual({
      session: ["I speak", "Mic", "Invite people", "End session"],
      account: accountRows,
      calm: null,
    });
    expect(rowsOn(guests, signedOut)).toEqual({
      session: ["I speak", "Mic", "Invite people", "Become a member"],
      account: [],
      calm: null,
    });
    expect(rowsOn(guests, signedInAsSam)).toEqual({
      session: ["I speak", "Mic", "Invite people", "Become a member"],
      account: accountRows,
      calm: null,
    });
  });

  test("away from a session the menu offers only the Account's rows, or a calm line while signed out", () => {
    const start = opened(frontDesk, ["en-GB"]).screen;
    const invited = guestChoosing().screen;
    const hostsEnded = next(hostInSession().screen, { kind: "message_arrived", text: '{"kind": "session_ended"}' });
    const guestsEnded = next(readyToRecord().screen, { kind: "message_arrived", text: '{"kind": "session_ended"}' });
    const signInFirst = "Your Credits and Receipts show here once you sign in.";

    expect(rowsOn(start, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(start, signedOut)).toEqual({ session: [], account: [], calm: signInFirst });
    expect(rowsOn(invited, signedOut)).toEqual({
      session: [],
      account: [],
      calm: "The session's choices show here once you join.",
    });
    expect(rowsOn(invited, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(hostsEnded.screen, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(guestsEnded.screen, signedOut)).toEqual({ session: [], account: [], calm: signInFirst });
  });

  test("the menu's button opens it at its rows and closes it, as does a tap outside it", () => {
    const open = nextMenu("closed", { kind: "menu_tapped" });

    expect(open.menu).toBe("rows");
    expect(nextMenu("rows", { kind: "menu_tapped" }).menu).toBe("closed");
    expect(nextMenu("receipts", { kind: "menu_tapped" }).menu).toBe("closed");
    expect(nextMenu("refund", { kind: "menu_left" }).menu).toBe("closed");
    expect(menuTitle(opened(frontDesk).screen, signedOut, open.menu)).toBe("Voicewell");
    expect(menuTitle(opened(frontDesk).screen, signedInAsSam, open.menu)).toBe("Account");
    expect(menuTitle(hostInSession().screen, signedInAsSam, open.menu)).toBe("Voicewell");
  });

  test("the Account's rows open their own panels from the menu, on Start and in a session, and back goes to the rows", () => {
    const panels = [
      ["credits", "Credits"],
      ["buy_credits", "Buy Credits"],
      ["receipts", "Receipts"],
      ["refund", "Refund"],
      ["delete_account", "Delete Account"],
    ] as const;

    for (const screen of [opened(frontDesk).screen, hostInSession().screen, readyToRecord().screen]) {
      for (const [row, title] of panels) {
        const tapped = menuAfter({ kind: "menu_row_tapped", row });

        expect(tapped).toEqual({ menu: row, happening: null, signInHappening: null });
        expect(menuOpenAt(screen, signedInAsSam, tapped.menu)).toBe(row);
        expect(menuTitle(screen, signedInAsSam, tapped.menu)).toBe(title);
        expect(nextMenu(tapped.menu, { kind: "menu_back_tapped" }).menu).toBe("rows");
      }
    }
    expect(rowsOn(opened(frontDesk).screen, signedInAsSam)).toMatchObject({ account: accountRows });
    expect(menuRows(opened(frontDesk).screen, signedInAsSam).account[0]).toMatchObject({ value: "$5.25" });
  });

  test("Sign out signs out and closes the menu, and a panel whose row has gone shows the menu's rows", () => {
    const tapped = menuAfter({ kind: "menu_row_tapped", row: "sign_out" });
    const out = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" }).signIn;

    expect(tapped).toEqual({ menu: "closed", happening: null, signInHappening: { kind: "sign_out_tapped" } });
    expect(menuOpenAt(opened(frontDesk).screen, out, "receipts")).toBe("rows");
    expect(menuOpenAt(opened(frontDesk).screen, signedOut, "refund")).toBe("rows");
    expect(menuOpenAt(hostInSession().screen, signedOut, "end_session")).toBe("end_session");
  });

  test("Mic in the menu records on this phone, and turned off lets go of the mic", () => {
    const micTapped = menuAfter({ kind: "menu_row_tapped", row: "mic" });
    const tapped = next(readyToRecord().screen, micTapped.happening ?? { kind: "join_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const off = next(started.screen, { kind: "mic_tapped" });

    expect(micTapped).toEqual({ menu: "rows", happening: { kind: "mic_tapped" }, signInHappening: null });
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    expect(menuRows(started.screen, signedOut).session).toContainEqual(
      expect.objectContaining({ label: "Mic", end: "on" }),
    );
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(menuRows(off.screen, signedOut).session).toContainEqual(
      expect.objectContaining({ label: "Mic", end: "off" }),
    );
  });

  test("End session's panel, confirmed, closes the menu and ends the session for everyone", () => {
    const confirmed = nextMenu("end_session", { kind: "menu_end_confirmed" });

    expect(confirmed).toEqual({ menu: "closed", happening: { kind: "end_confirmed" }, signInHappening: null });
    expect(next(hostInSession().screen, { kind: "end_confirmed" }).effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
    ]);
  });
});

describe("Becoming a member", () => {
  // A Guest's page, joined, with the menu open at Become a member's own panel.
  function guestOnBecomeAMember() {
    return readyToRecord();
  }

  // The ask a Guest's page signed in with sign-in-mark-2 makes to become a Member, from the Invite link's session.
  const askedToJoin = {
    kind: "ask_membership",
    headers: {
      "Sign-In-Mark": "sign-in-mark-2",
      "Session-Address": "https://session.voicewell.test",
      Invite: "invite-1",
    },
  };

  test("a Guest signed in becomes a Member of the session's Group from the menu, and is told it is at their Start", () => {
    const panel = guestOnBecomeAMember();
    const tapped = next(panel.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const became = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
    });

    assertInSession(panel.screen);
    const menu = menuAfter({ kind: "menu_row_tapped", row: "become_member" }).menu;
    expect(menuTitle(panel.screen, signedOut, menu)).toBe("Become a member");
    expect(membershipShown(panel.screen)).toEqual({
      kind: "offered",
      text: "Join this Group with Google to host its sessions too. Your voice is recognised either way.",
    });
    expect(tapped.effects).toEqual([askedToJoin]);
    assertInSession(tapped.screen);
    expect(membershipShown(tapped.screen)).toEqual({ kind: "asking", text: "Joining…" });
    assertInSession(became.screen);
    expect(membershipShown(became.screen)).toEqual({
      kind: "member",
      text: "You're a member of Book club. It's at your Start now.",
    });
    expect(menuRows(became.screen, signedOut).session.find(({ row }) => row === "become_member")?.value).toBe("Member");
  });

  test("a Guest sent in by the Front desk asks with the invite it was sent in with", () => {
    const joining = progressed(opened(frontDesk, ["en-GB"], "guest-mark-1").screen, {
      kind: "guest_way_in",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    });
    const inSession = next(joining.screen, {
      kind: "message_arrived",
      text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
    });

    const tapped = next(inSession.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });

    expect(tapped.effects).toEqual([askedToJoin]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const tapped = next(guestOnBecomeAMember().screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const refused = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "membership_refused", "why": "Only someone in a session, or just after it ends, can join its Group."}',
    });
    const again = next(refused.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const unreached = next(again.screen, { kind: "membership_unreached" });

    assertInSession(refused.screen);
    expect(membershipShown(refused.screen)).toEqual({
      kind: "refused",
      text: "Only someone in a session, or just after it ends, can join its Group.",
    });
    expect(again.effects).toEqual([askedToJoin]);
    assertInSession(unreached.screen);
    expect(membershipShown(unreached.screen)).toEqual({
      kind: "refused",
      text: "Voicewell couldn't be reached. Please try again.",
    });
  });

  test("the Host's page offers no Become a member, as the Host hosts already", () => {
    const hosts = hostInSession().screen;

    assertInSession(hosts);
    expect(menuRows(hosts, signedInAsSam).session.map(({ row }) => row)).not.toContain("become_member");
    expect(membershipShown(hosts)).toBeNull();
  });
});

describe("Ending a session", () => {
  test("the Host's page is warned when its Credits cover 5 minutes more", () => {
    const warned = next(hostInSession().screen, { kind: "message_arrived", text: '{"kind": "credits_running_low"}' });

    expect(warned.screen).toMatchObject({
      notes: [
        {
          after: -1,
          text: "5 minutes of Credits left. Buy Credits in the menu to carry on, or the session ends when they run out",
        },
      ],
    });
  });

  test("when the session ends, every page lets go of it and shows it has ended, offering the Host alone Start", () => {
    const recording = next(next(hostInSession().screen, { kind: "record_tapped" }).screen, {
      kind: "recorder_started",
      rate: 48000,
      at: 3,
    });
    const ended = '{"kind": "session_ended"}';

    const hosts = next(recording.screen, { kind: "message_arrived", text: ended });
    const guests = next(readyToRecord().screen, { kind: "message_arrived", text: ended });

    expect(hosts).toEqual({
      screen: {
        kind: "session_ended",
        speaks: "eng_Latn",
        hosted: { receipt: null },
        membership: null,
        notStarted: null,
      },
      effects: [
        { kind: "let_go", connection: "text" },
        { kind: "let_go", connection: "audio" },
        { kind: "ask_receipt", after: 0, headers: { "Start-Mark": "host-mark-1" } },
      ],
    });
    expect(guests).toMatchObject({
      screen: { kind: "session_ended", speaks: "kor_Hang", hosted: null },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(
      next(hosts.screen, { kind: "start_tapped", signInMark: "sign-in-mark-1", group: trial, at: 0 }),
    ).toMatchObject({
      screen: { kind: "starting" },
    });
  });
});

describe("Ended", () => {
  const ended = { kind: "message_arrived", text: '{"kind": "session_ended"}' } as const;

  // A Receipt as the Front desk hands it over, figure by figure, totalling `total` and leaving `after`.
  function receiptOf(total: string, after: string) {
    return {
      date: "Thu 18 Dec",
      computer: "L4 · $0.80/hour",
      start_up: "2 min",
      session: "74 min",
      computer_cost: "$1.01",
      tokens_in: "412,300 · $0.10/M",
      tokens_out: "82,900 · $0.50/M",
      translation_cost: "$0.83",
      total,
      credits_before: "$14.24",
      credits_after: after,
      out_of_credits: false,
    };
  }

  // The Front desk's answer that the Host is signed in, its Account holding `credits`, with `receipts`, newest first.
  function hostSignedIn(credits: string, receipts: readonly object[]) {
    return JSON.stringify({
      kind: "signed_in",
      mark: "sign-in-mark-1",
      name: "Enoch",
      credits,
      history: [],
      receipts,
      buy_offers: [],
    });
  }

  // The Front desk's answer to the Host's page asking for its ended session's Receipt: `receipt`, or none kept yet.
  function receiptAnswer(receipt: object | null) {
    return JSON.stringify(receipt === null ? { kind: "receipt_not_yet" } : { kind: "receipt_kept", receipt });
  }

  test("the Host's Ended asks for this session's Receipt until it is kept, then shows its cost, the Credits left, the Receipt folded, and Start another session", () => {
    const headers = { "Start-Mark": "host-mark-1" };
    const lastWeeks = receiptOf("$0.96", "$14.24");
    const ending = next(hostInSession().screen, ended);
    // The Account's answer still holds only last week's Receipt: the Front desk keeps this one up to a minute later.
    const signIn = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: hostSignedIn("$14.24", [lastWeeks]),
    }).signIn;
    const notYet = next(ending.screen, { kind: "receipt_answered", text: receiptAnswer(null), headers });
    const unreached = next(notYet.screen, { kind: "receipt_unreached", headers });
    const kept = next(unreached.screen, {
      kind: "receipt_answered",
      text: receiptAnswer(receiptOf("$1.84", "$12.40")),
      headers,
    });
    assertEnded(ending.screen);
    assertEnded(kept.screen);

    expect(ending.effects).toContainEqual({ kind: "ask_receipt", after: 0, headers });
    expect(notYet.effects).toEqual([{ kind: "ask_receipt", after: 2, headers }]);
    expect(unreached.effects).toEqual([{ kind: "ask_receipt", after: 2, headers }]);
    expect(kept.effects).toEqual([]);
    // Until the Front desk hands over this session's Receipt, none is shown, though the Account holds an older one.
    expect(signIn).toMatchObject({ receipts: [lastWeeks] });
    expect(endedShown(ending.screen)).toEqual({
      kind: "host",
      title: "This session has ended.",
      receipt: null,
      start: "Start another session",
    });
    expect(endedShown(kept.screen)).toEqual({
      kind: "host",
      title: "This session has ended.",
      receipt: {
        cost: "$1.84",
        creditsLeft: "$12.40",
        lines: [
          { kind: "figure", label: "Date", value: "Thu 18 Dec" },
          { kind: "figure", label: "Computer", value: "L4 · $0.80/hour" },
          { kind: "figure", label: "Start-up", value: "2 min" },
          { kind: "figure", label: "Session", value: "74 min" },
          { kind: "figure", label: "Computer cost", value: "$1.01" },
          { kind: "figure", label: "Tokens in", value: "412,300 · $0.10/M" },
          { kind: "figure", label: "Tokens out", value: "82,900 · $0.50/M" },
          { kind: "figure", label: "Translation cost", value: "$0.83" },
          { kind: "total", label: "Total", value: "$1.84" },
          { kind: "figure", label: "Credits before", value: "$14.24" },
          { kind: "figure", label: "Credits after", value: "$12.40" },
        ],
      },
      start: "Start another session",
    });
    // Start another session starts at once, for the Group Start holds, and an answer arriving after asks no more.
    const another = next(kept.screen, { kind: "start_tapped", signInMark: "sign-in-mark-1", group: trial, at: 0 });
    expect(another).toEqual({
      screen: { kind: "starting", speaks: "eng_Latn", pace: { since: 0, expectedSeconds: 180 } },
      effects: [
        { kind: "keep_start", kept: JSON.stringify({ group: trial, speaks: "eng_Latn" }) },
        { kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" } },
      ],
    });
    expect(next(another.screen, { kind: "receipt_answered", text: receiptAnswer(null), headers }).effects).toEqual([]);
  });

  test("a Receipt of a session ended as the Host's Credits ran out says so last", () => {
    const screen = next(next(hostInSession().screen, ended).screen, {
      kind: "receipt_answered",
      text: receiptAnswer({ ...receiptOf("$0.20", "$0.00"), out_of_credits: true }),
      headers: { "Start-Mark": "host-mark-1" },
    }).screen;
    assertEnded(screen);
    const shown = endedShown(screen);

    expect(shown.kind === "host" ? shown.receipt?.lines.at(-1) : undefined).toEqual({
      kind: "note",
      label: "Ended because your Credits ran out",
    });
  });

  test("a Guest's Ended offers Become a member, which the Front desk grants for half an hour after the end", () => {
    const screen = next(readyToRecord().screen, ended).screen;
    assertEnded(screen);
    const tapped = next(screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const became = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
    });
    const why = "Only someone in a session, or just after it ends, can join its Group.";
    const tooLate = next(tapped.screen, {
      kind: "membership_answered",
      text: JSON.stringify({ kind: "membership_refused", why }),
    });

    expect(endedShown(screen)).toEqual({
      kind: "guest",
      title: "This session has ended.",
      line: null,
      becomeMember: true,
    });
    expect(tapped.effects).toEqual([
      {
        kind: "ask_membership",
        headers: {
          "Sign-In-Mark": "sign-in-mark-2",
          "Session-Address": "https://session.voicewell.test",
          Invite: "invite-1",
        },
      },
    ]);
    assertEnded(became.screen);
    expect(membershipShown(became.screen)).toEqual({
      kind: "member",
      text: "You're a member of Book club. It's at your Start now.",
    });
    expect(endedShown(became.screen)).toMatchObject({ becomeMember: false });
    // Later, Ended says calmly why not, and still offers it.
    assertEnded(tooLate.screen);
    expect(membershipShown(tooLate.screen)).toEqual({ kind: "refused", text: why });
    expect(endedShown(tooLate.screen)).toMatchObject({ becomeMember: true });
  });

  test("a Guest who became a Member in the session isn't offered Become a member on Ended", () => {
    const tapped = next(readyToRecord().screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const member = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
    });

    const screen = next(member.screen, ended).screen;
    assertEnded(screen);

    expect(endedShown(screen)).toEqual({
      kind: "guest",
      title: "This session has ended.",
      line: null,
      becomeMember: false,
    });
  });
});

describe("Start", () => {
  // What the phone kept from the last start: the Book club Group, speaking Korean.
  const keptStart = JSON.stringify({ group: { id: "group-2", name: "Book club" }, speaks: "kor_Hang" });
  const accountAnswer =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "history": [], ' +
    '"receipts": [], "buy_offers": []}';

  // The page's sign-in, opened keeping the sign-in mark and `kept`, told it is signed in.
  function signedInKeeping(kept: string | null) {
    return nextSignIn(signInOpened("sign-in-mark-1", kept).signIn, { kind: "sign_in_answered", text: accountAnswer });
  }

  test("a returning Host starts with one tap for the remembered Group and I speak", () => {
    const page = opened(frontDesk, ["en-GB"], null, keptStart);
    const signIn = signedInKeeping(keptStart);

    const started = next(page.screen, startTapped(signIn.signIn, 0));

    expect(startShown(onStart(page.screen), signIn.signIn)).toEqual({
      kind: "signed_in",
      title: "New session",
      problem: null,
      group: "Book club",
      speaks: "한국어",
      start: "Start session",
    });
    expect(started).toEqual({
      screen: { kind: "starting", speaks: "kor_Hang", pace: { since: 0, expectedSeconds: 180 } },
      effects: [
        { kind: "keep_start", kept: keptStart },
        { kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-2" } },
      ],
    });
  });

  test("choosing another Group from the Group row starts the session for it", () => {
    const signIn = signedInKeeping(keptStart);
    const page = opened(frontDesk, ["en-GB"], null, keptStart);

    const tapped = nextSignIn(signIn.signIn, { kind: "group_row_tapped" });
    const listed = nextSignIn(tapped.signIn, { kind: "groups_answered", text: JSON.stringify(ownersGroups) });
    const chosen = nextSignIn(listed.signIn, { kind: "group_chosen", group: trial });

    expect(signIn.effects).toContainEqual({
      kind: "ask_groups",
      ask: "groups",
      headers: { "Sign-In-Mark": "sign-in-mark-1" },
    });
    expect(tapped.effects).toEqual([
      { kind: "ask_groups", ask: "groups", headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(groupChoice(listed.signIn)).toEqual({
      groups: [
        { id: "trial", name: "Trial", chosen: false },
        { id: "group-2", name: "Book club", chosen: true },
      ],
      making: false,
    });
    expect(startShown(onStart(page.screen), chosen.signIn)).toMatchObject({ group: "Trial" });
    expect(next(page.screen, startTapped(chosen.signIn, 0)).effects).toContainEqual({
      kind: "start_session",
      headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" },
    });
  });

  test("a Host with no Group makes one from the Group row, named in any script, and starts the session for it", () => {
    const signIn = signedInKeeping(null);
    const none = nextSignIn(signIn.signIn, {
      kind: "groups_answered",
      text: '{"kind": "groups", "ids": [], "names": []}',
    });
    const page = opened(frontDesk, ["en-GB"]);

    const blank = nextSignIn(none.signIn, { kind: "group_named", name: "   " });
    const named = nextSignIn(none.signIn, { kind: "group_named", name: " 독서 모임 " });
    const made = nextSignIn(named.signIn, {
      kind: "group_made_answered",
      text: '{"kind": "group_made", "group": "group-3", "name": "독서 모임"}',
    });

    expect(startShown(onStart(page.screen), none.signIn)).toMatchObject({ group: "Make one first" });
    expect(groupChoice(none.signIn)).toEqual({ groups: [], making: true });
    expect(next(page.screen, startTapped(none.signIn, 0))).toEqual({
      screen: {
        kind: "start",
        speaks: "eng_Latn",
        problem: { why: "Make a Group first, from the Group row." },
      },
      effects: [],
    });
    expect(blank.effects).toEqual([]);
    expect(named.effects).toEqual([
      {
        kind: "ask_groups",
        ask: "make_group",
        headers: { "Sign-In-Mark": "sign-in-mark-1", "Group-Name": "%EB%8F%85%EC%84%9C%20%EB%AA%A8%EC%9E%84" },
      },
    ]);
    expect(startShown(onStart(page.screen), made.signIn)).toMatchObject({ group: "독서 모임" });
    expect(next(page.screen, startTapped(made.signIn, 0)).effects).toContainEqual({
      kind: "start_session",
      headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-3" },
    });
  });

  test("a remembered Group the Account no longer has gives way to its first; and Groups not reached say so on Start", () => {
    const gone = JSON.stringify({ group: { id: "gone", name: "Gone" }, speaks: "eng_Latn" });
    const signIn = signedInKeeping(gone);
    const page = opened(frontDesk, ["en-GB"], null, gone);

    const listed = nextSignIn(signIn.signIn, { kind: "groups_answered", text: JSON.stringify(ownersGroups) });
    const unreadable = nextSignIn(signIn.signIn, { kind: "groups_answered", text: "<html>Bad Gateway</html>" });
    const unreached = nextSignIn(signIn.signIn, { kind: "groups_unreached" });

    expect(startShown(onStart(page.screen), signIn.signIn)).toMatchObject({ group: "Gone" });
    expect(startShown(onStart(page.screen), listed.signIn)).toMatchObject({ group: "Trial" });
    for (const step of [unreadable, unreached]) {
      expect(startShown(onStart(page.screen), step.signIn)).toMatchObject({
        problem: "Voicewell couldn't be reached. Please try again.",
      });
    }
  });

  test("a start that couldn't start shows its reason on Start and offers Start session, which starts again", () => {
    const signIn = signedInKeeping(keptStart).signIn;
    const steps = [
      progressed(hostStartingUp().screen, { kind: "start_failed", why: "The GPU didn't get ready in 10 minutes." }),
      next(hostStarting().screen, {
        kind: "front_desk_answered",
        text: '{"kind": "start_failed", "why": "Starting a session needs $0.14 of Credits. You have $0.00."}',
      }),
      next(hostStarting().screen, { kind: "front_desk_answered", text: '{"kind": "all_rooms_busy"}' }),
      next(hostStarting().screen, { kind: "front_desk_unreached" }),
    ];

    expect(steps.map((step) => startShown(onStart(step.screen), signIn))).toEqual(
      [
        "The GPU didn't get ready in 10 minutes.",
        "Starting a session needs $0.14 of Credits. You have $0.00.",
        "All rooms are busy, try again soon.",
        "Voicewell couldn't be reached. Please try again.",
      ].map((problem) => ({
        kind: "signed_in",
        title: "New session",
        problem,
        group: "Book club",
        speaks: "English",
        start: "Start session",
      })),
    );
    for (const { screen } of steps) {
      expect(next(screen, startTapped(signIn, 0)).effects).toContainEqual({
        kind: "start_session",
        headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-2" },
      });
    }
  });

  test("a link that doesn't let in shows its reason on Start; a Guest whose connection dropped goes back in with its invite", () => {
    const signIn = signedInKeeping(keptStart).signIn;
    const guestLost = next(readyToRecord().screen, {
      kind: "connection_closed",
      connection: "text",
      closed: "DROPPED",
    });
    const notLetIn = next(guestJoining().screen, {
      kind: "connection_closed",
      connection: "text",
      closed: "NOT_LET_IN",
    });

    const backIn = progressed(guestLost.screen, guestsWayIn);

    expect(guestLost.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "ask_progress", after: 2, headers: { "Start-Mark": "guest-mark-1" } },
    ]);
    expect(backIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(inviteShown(backIn.screen, frontDesk)).toBe(inviteLink);
    expect(startShown(onStart(notLetIn.screen), signIn)).toMatchObject({
      problem: "This link doesn't let you into the session.",
      start: "Start session",
    });
  });

  test("signed out, Start offers only Continue with Google, under one line saying what Voicewell does", () => {
    const signIn = nextSignIn(signInOpened(null).signIn, {
      kind: "sign_in_answered",
      text: '{"kind": "signed_out", "google_client_id": "client-1"}',
    }).signIn;

    expect(startShown(onStart(opened(frontDesk, ["en-GB"]).screen), signIn)).toEqual({
      kind: "signed_out",
      title: "Voicewell",
      line: "Live captions for everyone in the room, each in the language they read.",
      googleClientId: "client-1",
      problem: null,
    });
    expect(startShown(onStart(opened(frontDesk, ["en-GB"]).screen), signInOpened(null).signIn)).toBeNull();
  });
});

describe("Signing in", () => {
  const signedOut = '{"kind": "signed_out", "google_client_id": "client-1"}';
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "history": ' +
    '["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"], "receipts": ' +
    `[${JSON.stringify(aReceipt)}], "buy_offers": []}`;
  const shownSignedIn = {
    kind: "signed_in",
    name: "Sam",
    credits: "$5.25",
    history: ["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"],
    receipts: [aReceipt],
    buys: [],
    buyNote: null,
    refundNote: null,
    deleteNote: null,
  };
  // The sign-in of a page that opened keeping no sign-in mark, told it is signed out.
  function offeredGoogle(): SignIn {
    return nextSignIn(signInOpened(null).signIn, { kind: "sign_in_answered", text: signedOut }).signIn;
  }

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = signInOpened(null);
    const told = nextSignIn(opening.signIn, { kind: "sign_in_answered", text: signedOut });

    expect(opening.effects).toEqual([{ kind: "ask_front_desk", ask: "account", after: 0, headers: {} }]);
    expect(signInShown(opening.signIn)).toBeNull();
    expect(told.effects).toEqual([{ kind: "keep_sign_in", mark: null }]);
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("signing in with Google keeps the sign-in mark, so the page stays signed in after a reload, showing its Credits and their history", () => {
    const google = nextSignIn(offeredGoogle(), { kind: "google_signed_in", idToken: "id-token-1" });
    const told = nextSignIn(google.signIn, { kind: "sign_in_answered", text: signedIn });
    const reloaded = signInOpened("sign-in-mark-1");
    const toldAfterReload = nextSignIn(reloaded.signIn, { kind: "sign_in_answered", text: signedIn });

    expect(google.effects).toEqual([
      { kind: "ask_front_desk", ask: "sign_in", after: 0, headers: { "Google-Id-Token": "id-token-1" } },
    ]);
    expect(told.effects).toEqual([
      { kind: "keep_sign_in", mark: "sign-in-mark-1" },
      { kind: "ask_groups", ask: "groups", headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(told.signIn)).toEqual(shownSignedIn);
    expect(reloaded.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(toldAfterReload.signIn)).toEqual(shownSignedIn);
  });

  test("signing out forgets the sign-in mark and offers Google's sign-in button again", () => {
    const signedInPage = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
    });

    const out = nextSignIn(signedInPage.signIn, { kind: "sign_out_tapped" });
    const told = nextSignIn(out.signIn, { kind: "sign_in_answered", text: signedOut });

    expect(out.effects).toEqual([
      { kind: "keep_sign_in", mark: null },
      { kind: "ask_front_desk", ask: "sign_out", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("when the Front desk can't be reached, the page asks whether it is signed in again in 2 seconds", () => {
    const unreached = nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_unreached" });
    const unreadable = nextSignIn(unreached.signIn, { kind: "sign_in_answered", text: "<html>Bad Gateway</html>" });

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([
        { kind: "ask_front_desk", ask: "account", after: 2, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      ]);
    }
  });

  test("once a session ends, the page asks for its Account now and again after its GPU's last minute is charged, to show its Receipt", () => {
    const signedInPage = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
    });

    const ended = nextSignIn(signedInPage.signIn, { kind: "session_ended" });
    const unreached = nextSignIn(ended.signIn, { kind: "sign_in_unreached" });
    const whileSignedOut = nextSignIn(offeredGoogle(), { kind: "session_ended" });

    expect(ended.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      { kind: "ask_front_desk", ask: "account", after: 75, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    // Receipts not reached stay as last shown.
    expect(unreached.effects).toEqual([]);
    expect(signInShown(unreached.signIn)).toEqual(signInShown(signedInPage.signIn));
    expect(whileSignedOut.effects).toEqual([]);
  });
});

describe("Recording", () => {
  test("the session is told the Phone's own rate and clock before any audio, and each stretch heard is numbered on from the tap", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });

    const started = next(tapped.screen, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = next(started.screen, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = next(first.screen, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

    expect(started.effects).toEqual([
      { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", rate: 44100, at: 12.5 } },
      { kind: "keep_recording", connection: "audio" },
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
  test("a Bubble shows its words, a later one with its id replaces it in place, and it goes when it ends", () => {
    const ann = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": [], "heard": ["good"], "speaking": false, "not_translated": false}',
    });
    const bob = next(ann.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": ["네"], "spoken": [], "heard": ["yes"], "speaking": false, "not_translated": false}',
    });
    const grown = next(bob.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": ["좋은", "아침입니다"], "spoken": [], "heard": ["good", "morning"], "speaking": false, "not_translated": false}',
    });
    const ended = next(grown.screen, { kind: "message_arrived", text: '{"kind": "bubble_ended", "id": 0}' });

    expect(bubblesOn(ann.screen)).toEqual([[0, "좋은", ""]]);
    expect(bubblesOn(grown.screen)).toEqual([
      [1, "좋은 아침입니다", ""],
      [2, "네", ""],
    ]);
    expect(bubblesOn(ended.screen)).toEqual([[2, "네", ""]]);
    expect([ann, bob, grown, ended].map((step) => step.effects)).toEqual([[], [], [], []]);
  });

  test("after a correction only the words it changed show as just corrected, and plain again once their time is over", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    // Voice 2's line is moved to Voice 1, so the session sends Bubble 0 again, made one with it, then the correction.
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    assertInSession(corrected.screen);
    const over = next(corrected.screen, { kind: "just_corrected_over", correction: corrected.screen.corrections });

    assertInSession(shown.screen);
    assertInSession(over.screen);
    expect(bubbleLook(shown.screen, shown.screen.bubbles[0]!)).toEqual({ kind: "plain" });
    // "저녁" among its translated words and "네" among its Partial words are new.
    expect(bubbleLook(corrected.screen, corrected.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [1],
    });
    expect(corrected.effects).toEqual([{ kind: "just_corrected_for", seconds: 2, correction: 1 }]);
    expect(bubbleLook(over.screen, over.screen.bubbles[0]!)).toEqual({ kind: "plain" });
  });

  test("a word a correction changed stops showing as just corrected once other words take its place", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    // Its Partial words' translation arrives while the correction still shows.
    const translated = told(corrected.screen, [bubbleOf(0, 1, ["좋은", "저녁", "아침", "이에요", "예"])]);

    assertInSession(translated.screen);
    expect(bubbleLook(translated.screen, translated.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [],
    });
  });

  test("a voice change that ended in no correction leaves nothing to mark at the next correction", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은"])]);
    // Voice 2 is merged into Voice 1 with no line or Bubble of its own, so no correction is sent.
    const merged = told(shown.screen, [{ kind: "voice_changed", was: 2, voice: 1, lines: [] }]);
    const grown = told(merged.screen, [bubbleOf(0, 1, ["좋은", "아침"])]);
    const corrected = told(grown.screen, [
      { kind: "voice_changed", was: 3, voice: 1, lines: [4] },
      bubbleOf(0, 1, ["좋은", "아침", "네"]),
      { kind: "corrected", lines: [4], bubbles: [0] },
    ]);

    assertInSession(corrected.screen);
    expect(bubbleLook(corrected.screen, corrected.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [2],
      spoken: [],
    });
  });

  test("a Bubble a correction moved to another Voice shows its Voice name as just corrected, not its words", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은"]), bubbleOf(1, 2, ["네", "맞아요"])]);
    // Voice 2's lines are moved to Voice 3, so the session sends Bubble 1 again as Voice 3's, then the correction.
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 3, lines: [1] },
      bubbleOf(1, 3, ["네", "맞아요"]),
      { kind: "corrected", lines: [1], bubbles: [] },
    ]);

    const screen = corrected.screen;
    assertInSession(screen);
    expect(screen.bubbles.map((bubble) => bubbleLook(screen, bubble))).toEqual([
      { kind: "plain" },
      { kind: "voice_corrected" },
    ]);
  });

  test("a Bubble shows the Speaking cue while more of its words may show, and none once they won't", () => {
    const speaking = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [], "spoken": [], "heard": ["good"], "speaking": true, "not_translated": false}',
    });
    const done = next(speaking.screen, { kind: "message_arrived", text: bubbleSent(0, "좋은") });

    assertInSession(speaking.screen);
    assertInSession(done.screen);
    expect(speakingCue(speaking.screen.bubbles[0]!)).toBe("• • •");
    expect(speakingCue(done.screen.bubbles[0]!)).toBeNull();
  });
  test("a Bubble shows each word kind as its own kind: its Final words plain, then its Partial words marked", () => {
    const live = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": ["아침"], "heard": [], "speaking": false, "not_translated": false}',
    });
    const saved = next(live.screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });

    assertInSession(live.screen);
    assertInSession(saved.screen);
    expect(wordsShown(live.screen.bubbles[0]!)).toEqual([
      { kind: "final", words: ["좋은"] },
      { kind: "partial", words: ["아침"] },
    ]);
    expect(wordsShown(saved.screen.bubbles[0]!)).toEqual([{ kind: "final", words: ["좋은 아침"] }]);
  });

  test("each Voice keeps one of eight Speaker colours, the same for each of its Bubbles, and a line with no voice has none", () => {
    let screen = readyToRecord().screen;
    for (const [id, voice] of [
      [0, 1],
      [1, 2],
      [2, 8],
      [3, 9],
      [4, 2],
      [5, 0],
    ]) {
      screen = next(screen, {
        kind: "message_arrived",
        text: JSON.stringify({ ...JSON.parse(bubbleSent(id as number, "네")), voice }),
      }).screen;
    }

    assertInSession(screen);
    expect(screen.bubbles.map((bubble) => speakerColour(bubble.voice))).toEqual([1, 2, 8, 1, 2, null]);
  });
});

describe("The round mark beside each Bubble", () => {
  // The round mark beside each Bubble `screen` shows, in order: its Voice name's first letter, or "person" for the icon.
  function marksOn(screen: Screen) {
    assertInSession(screen);
    return screen.bubbles.map((bubble) => {
      const mark = voiceMark(screen, bubble.voice);
      return mark.kind === "letter" ? mark.letter : "person";
    });
  }

  test("a Bubble's mark is its Voice name's first letter, or the person icon while unnamed, and changes when the Voice is named", () => {
    const shown = told(readyToRecord().screen, [
      bubbleOf(0, 1, ["네"]),
      bubbleOf(1, 2, ["좋아요"]),
      bubbleOf(2, 0, ["음"]),
    ]);

    const named = told(shown.screen, [
      { kind: "voice_named", voice: 1, name: "mina" },
      { kind: "voice_named", voice: 2, name: "Ōta" },
    ]);

    expect(marksOn(shown.screen)).toEqual(["person", "person", "person"]);
    expect(marksOn(named.screen)).toEqual(["M", "Ō", "person"]);
  });
});

describe("An empty session", () => {
  test("a Guest in a session with no Bubbles sees the listening line, and the Host sees none, having the Invite card", () => {
    const guest = readyToRecord().screen;
    const host = hostInSession().screen;
    const spoken = next(guest, { kind: "message_arrived", text: bubbleSent(0, "네") }).screen;
    assertInSession(guest);
    assertInSession(host);
    assertInSession(spoken);

    expect(listeningLine(guest)).toBe("Listening. Captions show here as people speak.");
    expect(listeningLine(host)).toBeNull();
    expect(listeningLine(spoken)).toBeNull();
  });
});

describe("Saying I speak", () => {
  test("changing I speak from the menu tells the session, shows in the menu, and keeps the Bubbles shown as they were", () => {
    const shown = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });
    const choosing = menuAfter({ kind: "menu_row_tapped", row: "i_speak" });
    const chosen = nextMenu(choosing.menu, { kind: "menu_language_chosen", language: "eng_Latn" });

    const changed = next(shown.screen, chosen.happening ?? { kind: "join_tapped" });

    expect(choosing.menu).toBe("i_speak");
    expect(chosen.menu).toBe("rows");
    expect(menuRows(changed.screen, signedOut).session.find(({ row }) => row === "i_speak")?.value).toBe("English");
    expect(feedOf(changed.screen)).toEqual(["좋은 아침"]);
    expect(changed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
    ]);
  });
});

describe("The session's languages", () => {
  test("a Bubble in a language no Phone speaks is marked not translated", () => {
    const sent = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "bonjour", true) });
    const heard = next(sent.screen, { kind: "message_arrived", text: bubbleSent(1, "안녕하세요") });

    expect(heard.screen.kind === "in_session" ? heard.screen.bubbles.map(notTranslatedMark) : []).toEqual([
      "Another language · not translated",
      null,
    ]);
  });
});

describe("Naming a voice", () => {
  // A Guest's page showing a Bubble of Voice 2, numbered 4, and a Bubble with no voice yet, numbered 5.
  function showingVoice2() {
    const voice2 = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 4, "voice": 2, "translated": ["네"], "spoken": ["좋아요"], "heard": [], "speaking": false, "not_translated": false}',
    });
    return next(voice2.screen, {
      kind: "message_arrived",
      text: bubbleSent(5, "음").replace('"voice":1', '"voice":0'),
    });
  }

  // What the naming card on `screen` shows, as text, or null when it shows none.
  function cardOn(screen: Screen) {
    const card = screen.kind === "in_session" ? namingCard(screen) : null;
    return card === null ? null : { who: card.who, said: text(card.said) };
  }

  test("tapping a voice's Bubble shows what it said, and saving a name tells the session that voice's name", () => {
    const noVoice = next(showingVoice2().screen, { kind: "bubble_tapped", bubble: 5 });
    const tapped = next(showingVoice2().screen, { kind: "bubble_tapped", bubble: 4 });
    const blank = next(tapped.screen, { kind: "name_saved", name: "  " });
    const saved = next(blank.screen, { kind: "name_saved", name: " Mina " });

    expect(cardOn(noVoice.screen)).toBeNull();
    expect(cardOn(tapped.screen)).toEqual({ who: "Voice 2", said: "네 좋아요" });
    expect(cardOn(blank.screen)).toEqual({ who: "Voice 2", said: "네 좋아요" });
    expect(blank.effects).toEqual([]);
    expect(cardOn(saved.screen)).toBeNull();
    expect(saved.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 2, name: "Mina" } },
    ]);
  });
});

// The feed `screen` shows, in order: each Bubble's words and each note.
function feedOf(screen: Screen): string[] {
  if (screen.kind !== "in_session") {
    return [];
  }
  return feedShown(screen).map((item) => (item.kind === "note" ? item.text : text(item.bubble.translated)));
}

describe("Buying Credits", () => {
  const offeredBuy =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Enoch", "credits": "$0.00", "history": [], "receipts": [], ' +
    '"buy_offers": ["You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, ' +
    'you get $4.10.", "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47."]}';
  // The sign-in of a page signed in to an Account offered Buy.
  function buying(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: offeredBuy }).signIn;
  }

  test("an Account offered Buy sees each amount with exactly what it gets, and tapping one opens Stripe's Checkout page for it", () => {
    const tapped = nextSignIn(buying(), { kind: "buy_tapped", offer: 1 });
    const opened = nextSignIn(tapped.signIn, {
      kind: "buy_answered",
      text: '{"kind": "checkout_opened", "address": "https://checkout.stripe.test/1"}',
    });

    expect(signInShown(buying())).toMatchObject({
      buys: [
        "You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, you get $4.10.",
        "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47.",
      ],
      buyNote: null,
    });
    expect(tapped.effects).toEqual([
      { kind: "ask_buy", headers: { "Sign-In-Mark": "sign-in-mark-1", "Buy-Offer": "1" } },
    ]);
    expect(opened.effects).toEqual([{ kind: "open_checkout", address: "https://checkout.stripe.test/1" }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_unreached",
    });
    const unreadable = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_answered",
      text: "<html>Bad Gateway</html>",
    });

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([{ kind: "close_checkout" }]);
      expect(signInShown(step.signIn)).toMatchObject({ buyNote: "Buying couldn't start. Try again." });
      expect(nextSignIn(step.signIn, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
    }
  });
});

describe("Refunds", () => {
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  const refundedSignedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.00", "history": ' +
    '["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"], "receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in to an Account holding $13.47 of Credits.
  function holding(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: signedIn }).signIn;
  }
  // The sign-in after tapping Refund and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, { kind: "refund_answered", text });
  }

  test("tapping Refund asks for it, then says how much is coming back and shows the Credits left", () => {
    const tapped = nextSignIn(holding(), { kind: "refund_tapped" });
    const refunded = answered(
      '{"kind": "refunded", "text": "$8.47 is on its way back to the card you paid with. Gifts are never refunded."}',
    );
    const shown = nextSignIn(refunded.signIn, { kind: "sign_in_answered", text: refundedSignedIn });

    expect(tapped.effects).toEqual([{ kind: "ask_refund", headers: { "Sign-In-Mark": "sign-in-mark-1" } }]);
    expect(refunded.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(shown.signIn)).toMatchObject({
      credits: "$5.00",
      history: ["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"],
      refundNote: "$8.47 is on its way back to the card you paid with. Gifts are never refunded.",
    });
  });

  test("a refund asked while hosting says it is made when the session ends", () => {
    const held = answered('{"kind": "refund_held"}');

    expect(signInShown(held.signIn)).toMatchObject({
      refundNote: "Your refund will be made when your session ends.",
    });
    expect(signInShown(nextSignIn(held.signIn, { kind: "session_ended" }).signIn)).toMatchObject({ refundNote: null });
  });

  test("when Refund gets no answer it says so, and Refund can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, { kind: "refund_unreached" });
    const unreadable = answered("<html>Bad Gateway</html>");

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([]);
      expect(signInShown(step.signIn)).toMatchObject({ refundNote: "The refund couldn't be asked for. Try again." });
      expect(nextSignIn(step.signIn, { kind: "refund_tapped" }).effects).toHaveLength(1);
    }
  });
});

describe("Deleting an Account", () => {
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in as Sam.
  function signedInAsSam(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: signedIn }).signIn;
  }
  // The sign-in after tapping Delete my Account and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_answered",
      text,
    });
  }

  test("deleting the Account asks for it, then forgets the sign-in and offers Google's button again", () => {
    const tapped = nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" });
    const deleted = answered('{"kind": "account_deleted"}');
    const signedOut = nextSignIn(deleted.signIn, {
      kind: "sign_in_answered",
      text: '{"kind": "signed_out", "google_client_id": "client-1"}',
    });

    expect(tapped.effects).toEqual([{ kind: "ask_delete_account", headers: { "Sign-In-Mark": "sign-in-mark-1" } }]);
    expect(deleted.effects).toEqual([
      { kind: "keep_sign_in", mark: null },
      { kind: "ask_front_desk", ask: "account", after: 0, headers: {} },
    ]);
    expect(signInShown(signedOut.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("deleting while hosting says the Account is deleted when the session ends, and it then signs out", () => {
    const held = answered('{"kind": "deletion_held"}');
    const ended = nextSignIn(held.signIn, { kind: "session_ended" });

    expect(held.effects).toEqual([]);
    expect(signInShown(held.signIn)).toMatchObject({
      deleteNote: "Your Account will be deleted when your session ends.",
    });
    expect(ended.effects).toContainEqual({
      kind: "ask_front_desk",
      ask: "account",
      after: 75,
      headers: { "Sign-In-Mark": "sign-in-mark-1" },
    });
  });

  test("when deleting gets no answer it says so, and it can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_unreached",
    });
    const unreadable = answered("<html>Bad Gateway</html>");

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([]);
      expect(signInShown(step.signIn)).toMatchObject({
        deleteNote: "Deleting your Account couldn't be asked for. Try again.",
      });
      expect(nextSignIn(step.signIn, { kind: "delete_account_tapped" }).effects).toHaveLength(1);
    }
  });
});
