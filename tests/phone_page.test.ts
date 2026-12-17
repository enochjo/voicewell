// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  copyLinkLabel,
  feedShown,
  inviteShown,
  menuItems,
  menuTitle,
  namingCard,
  next,
  notTranslatedMark,
  opened,
  type Screen,
  type Step,
  screensShown,
  speakingCue,
  startLabel,
  startUpBar,
} from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Host's page, after tapping to start a session, waiting for the Front desk's answer.
function hostStarting() {
  return next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", ownerPass: "owner-pass-1" });
}

// The Host's page, told by the Front desk its start has begun, keeping the Host mark "host-mark-1".
function hostStartingUp() {
  return next(hostStarting().screen, {
    kind: "front_desk_answered",
    status: 200,
    text: '{"kind": "starting", "mark": "host-mark-1"}',
  });
}

// `screen` told by the Front desk how its start is going, `answer`, as sent, when the page's own clock read `at`.
function progressed(screen: Screen, answer: object, at = 0) {
  return next(screen, { kind: "progress_answered", text: JSON.stringify(answer), at });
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

// An Invite link, the session's invite in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1";

// A Guest's page, opened from an Invite link, before it is told the session is ready.
function guestJoining() {
  return opened(inviteLink);
}

// A Guest's page, told the session is ready, choosing what it speaks.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  const invited = opened(inviteLink, deviceLanguages);
  return next(invited.screen, {
    kind: "message_arrived",
    text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
  });
}

// A Guest's page, joined speaking Korean, before anyone taps to record.
function readyToRecord() {
  return next(guestChoosing().screen, { kind: "join_tapped" });
}

// `screen` told the session's Source languages are `sourceLanguages`, with `here` Phones, as a Phone joined speaking
// `language`.
function toldLanguages(
  screen: Screen,
  sourceLanguages: readonly string[],
  here: number,
  language: string | null = null,
  yours = false,
) {
  return next(screen, {
    kind: "message_arrived",
    text: JSON.stringify({
      kind: "session_languages",
      spoken: sourceLanguages,
      here,
      change: "joined",
      language,
      yours,
    }),
  });
}

// A Bubble message, as sent, with `words` as heard, marked `notTranslated` or not.
function bubbleSent(id: number, words: string, notTranslated = false) {
  return JSON.stringify({
    kind: "bubble",
    id,
    voice: 1,
    translated: [{ text: words, kind: "heard" }],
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

// The Speaking cue each Bubble `screen` shows, in the order shown, for a reader who prefers reduced motion or not.
function cuesOn(screen: Screen, reducedMotion: boolean) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => speakingCue(bubble, reducedMotion));
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly { readonly text: string }[]): string {
  return words.map((word) => word.text).join(" ");
}

// Fails the test unless `screen` is in a session.
function assertInSession(screen: Screen): asserts screen is Extract<Screen, { readonly kind: "in_session" }> {
  expect(screen.kind).toBe("in_session");
}

// What `step` does, each audio frame it sends written out as its bytes, so the frame is compared byte for byte.
function doneWithBytes(step: Step) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

describe("Joining a session", () => {
  test("the page shows the session is ready when it is told so", () => {
    const started = hostStarting();
    const sentIn = hostJoining();

    const told = next(sentIn.screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    });

    expect(started.effects).toEqual([{ kind: "start_session", headers: { "Owner-Pass": "owner-pass-1" } }]);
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
        highlightedBubbles: new Map(),
        corrections: 0,
        recorder: { kind: "ready" },
        speaks: "eng_Latn",
        joined: true,
        sourceLanguages: [],
        here: 0,
        notes: [],
        naming: null,
        mark: "host-mark-1",
        menu: "closed",
        linkCopied: false,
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

  test("a page opened from an Invite link joins the session with the invite in its hidden part", () => {
    const invited = guestJoining();

    const told = readyToRecord();

    expect(invited.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(invited.screen.kind).not.toBe("start");
    expect(told.screen).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      hosting: null,
      bubbles: [],
      names: new Map(),
      highlightedBubbles: new Map(),
      corrections: 0,
      recorder: { kind: "ready" },
      speaks: "kor_Hang",
      joined: true,
      sourceLanguages: [],
      here: 0,
      notes: [],
      naming: null,
      mark: null,
      menu: "closed",
      linkCopied: false,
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
    expect(ended).toEqual({ screen: { kind: "start", speaks: "eng_Latn" }, effects: [] });
  });

  test("a second start while a session is starting or live goes in as a Guest with its invite", () => {
    const sentIn = progressed(hostStartingUp().screen, {
      kind: "guest_way_in",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    });

    expect(sentIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
  });
});

describe("Inviting people", () => {
  test("the Host's first Bubble is the Invite link, which joins a Guest's page, and a Guest sees no invite", () => {
    const hosts = next(hostJoining().screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    }).screen;
    const guests = readyToRecord().screen;
    assertInSession(hosts);
    assertInSession(guests);

    const shown = inviteShown(hosts, "https://voicewell.test/");

    expect(shown).toBe(inviteLink);
    expect(opened(shown ?? "").effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(inviteShown(guests, "https://voicewell.test/")).toBeNull();
  });

  test("Copy link copies the Invite link and says Copied for 2 seconds once it is copied", () => {
    const menu = next(hostInSession().screen, { kind: "menu_tapped" });
    const inviting = next(menu.screen, { kind: "menu_item_tapped", item: "invite_people" });
    const tapped = next(inviting.screen, { kind: "copy_link_tapped", link: inviteLink });
    const copied = next(tapped.screen, { kind: "link_copied" });
    const over = next(copied.screen, { kind: "copied_over" });
    const labels = [inviting, tapped, copied, over].map(({ screen }) => {
      assertInSession(screen);
      return copyLinkLabel(screen);
    });

    expect(tapped.effects).toEqual([{ kind: "copy", text: inviteLink }]);
    expect(copied.effects).toEqual([{ kind: "copied_for", seconds: 2 }]);
    expect(labels).toEqual(["Copy link", "Copy link", "Copied", "Copy link"]);
  });
});

describe("The menu", () => {
  // What the menu on `screen` shows: which panel is open, and each item it offers, by its label and value.
  function menuOn(screen: Screen) {
    assertInSession(screen);
    return {
      open: screen.menu,
      title: menuTitle(screen),
      items: menuItems(screen).map(({ label, value, look }) => [label, value, look]),
    };
  }

  test("the menu offers I speak and Mic to everyone, and Invite people and End session only to the Host", () => {
    const hosts = next(hostInSession().screen, { kind: "menu_tapped" });
    const guests = next(readyToRecord().screen, { kind: "menu_tapped" });
    const inviting = next(hosts.screen, { kind: "menu_item_tapped", item: "invite_people" });
    const back = next(inviting.screen, { kind: "menu_back_tapped" });
    const closed = next(back.screen, { kind: "menu_tapped" });

    expect(menuOn(hostInSession().screen).open).toBe("closed");
    expect(menuOn(hosts.screen)).toEqual({
      open: "items",
      title: "Voicewell",
      items: [
        ["Invite people", null, "opens"],
        ["I speak", "English", "opens"],
        ["Mic", "Off", "switches"],
        ["End session", null, "ends"],
      ],
    });
    expect(menuOn(guests.screen)).toEqual({
      open: "items",
      title: "Voicewell",
      items: [
        ["I speak", "한국어", "opens"],
        ["Mic", "Off", "switches"],
      ],
    });
    expect(menuOn(inviting.screen)).toMatchObject({ open: "invite_people", title: "Invite people" });
    expect(menuOn(back.screen).open).toBe("items");
    expect(menuOn(closed.screen).open).toBe("closed");
  });

  test("Mic in the menu records on this phone, and turned off lets go of the mic", () => {
    const opened = next(readyToRecord().screen, { kind: "menu_tapped" });
    const tapped = next(opened.screen, { kind: "menu_item_tapped", item: "mic" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const off = next(started.screen, { kind: "menu_item_tapped", item: "mic" });

    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    expect(menuOn(started.screen).items).toContainEqual(["Mic", "On", "switches"]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(menuOn(off.screen).items).toContainEqual(["Mic", "Off", "switches"]);
  });
});

describe("Ending a session", () => {
  test("End session asks the Host to confirm, and only once confirmed tells the session to end", () => {
    const opened = next(hostInSession().screen, { kind: "menu_tapped" });
    const asked = next(opened.screen, { kind: "menu_item_tapped", item: "end_session" });
    const changedMind = next(asked.screen, { kind: "menu_back_tapped" });

    const confirmed = next(asked.screen, { kind: "end_confirmed" });

    expect(asked.effects).toEqual([]);
    assertInSession(asked.screen);
    expect(asked.screen.menu).toBe("end_session");
    expect(menuTitle(asked.screen)).toBe("End the session for everyone?");
    expect(changedMind.effects).toEqual([]);
    expect(confirmed.effects).toEqual([{ kind: "tell_session", connection: "text", message: { kind: "end_session" } }]);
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
      screen: { kind: "session_ended", speaks: "eng_Latn", hosted: true },
      effects: [
        { kind: "let_go", connection: "text" },
        { kind: "let_go", connection: "audio" },
      ],
    });
    expect(guests).toEqual({
      screen: { kind: "session_ended", speaks: "kor_Hang", hosted: false },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(next(hosts.screen, { kind: "start_tapped", ownerPass: "owner-pass-1" }).effects).toEqual([
      { kind: "start_session", headers: { "Owner-Pass": "owner-pass-1" } },
    ]);
  });
});

describe("Starting a session", () => {
  test("start keeps the Host mark, and the start-up bar shows Getting a GPU, then Setting up filling over about 2 minutes", () => {
    const startingUp = hostStartingUp();
    const gettingAGpu = progressed(startingUp.screen, { kind: "getting_a_gpu" }, 1);
    const settingUp = progressed(gettingAGpu.screen, { kind: "setting_up" }, 10);
    const stillSettingUp = progressed(settingUp.screen, { kind: "setting_up" }, 70);
    const bar = (step: Step, at: number) => (step.screen.kind === "starting_up" ? startUpBar(step.screen, at) : null);

    expect(startingUp.effects).toEqual([
      { kind: "keep_mark", mark: "host-mark-1" },
      { kind: "ask_progress", after: 0, headers: { "Start-Mark": "host-mark-1" } },
    ]);
    for (const { effects } of [gettingAGpu, settingUp, stillSettingUp]) {
      expect(effects).toEqual([{ kind: "ask_progress", after: 2, headers: { "Start-Mark": "host-mark-1" } }]);
    }
    expect(bar(gettingAGpu, 9)).toEqual({ label: "Getting a GPU", filled: 0 });
    // Set up since 10 s: half filled a minute in, and held near the end from about 2 minutes on.
    expect(bar(stillSettingUp, 70)).toEqual({ label: "Setting up", filled: 0.5 });
    expect(bar(stillSettingUp, 200)).toEqual({ label: "Setting up", filled: 0.95 });
  });

  test("a start that couldn't start shows why in one line and offers Try again, which starts again", () => {
    const failed = progressed(hostStartingUp().screen, {
      kind: "start_failed",
      why: "The GPU didn't get ready in 10 minutes.",
    });

    expect(failed).toEqual({
      screen: { kind: "start_failed", why: "The GPU didn't get ready in 10 minutes.", speaks: "eng_Latn" },
      effects: [],
    });
    expect(startLabel(failed.screen)).toBe("Try again");
    expect(startLabel(opened(frontDesk, ["en-GB"]).screen)).toBe("Start session");
    expect(next(failed.screen, { kind: "start_tapped", ownerPass: "owner-pass-1" }).effects).toEqual([
      { kind: "start_session", headers: { "Owner-Pass": "owner-pass-1" } },
    ]);
  });

  test("a start the Front desk can't be reached for, or doesn't let in, shows why", () => {
    const started = next(opened(frontDesk, ["en"]).screen, { kind: "start_tapped", ownerPass: null });

    const unreached = next(started.screen, { kind: "front_desk_unreached" });
    const unreadable = next(started.screen, {
      kind: "front_desk_answered",
      status: 502,
      text: "<html>Bad Gateway</html>",
    });
    const notLetIn = next(started.screen, { kind: "front_desk_answered", status: 401, text: "" });

    expect(started.effects).toEqual([{ kind: "start_session", headers: {} }]);
    for (const step of [unreached, unreadable]) {
      expect(step).toEqual({
        screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again.", speaks: "eng_Latn" },
        effects: [],
      });
    }
    expect(notLetIn.screen).toEqual({
      kind: "start_failed",
      why: "Sessions can only be started by invitation for now.",
      speaks: "eng_Latn",
    });
  });

  test("while starting up, an answer the page can't read or can't get is asked again in 2 seconds", () => {
    const startingUp = hostStartingUp().screen;

    const unreadable = next(startingUp, { kind: "progress_answered", text: "<html>Bad Gateway</html>", at: 3 });
    const unreached = next(startingUp, { kind: "progress_unreached" });

    for (const step of [unreadable, unreached]) {
      expect(step).toEqual({
        screen: startingUp,
        effects: [{ kind: "ask_progress", after: 2, headers: { "Start-Mark": "host-mark-1" } }],
      });
    }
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
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": [{"text": "좋은", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}], "speaking": false, "not_translated": false}',
    });
    const bob = next(ann.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": [{"text": "네", "kind": "heard"}], "spoken": [], "heard": [{"text": "yes", "kind": "heard"}], "speaking": false, "not_translated": false}',
    });
    const grown = next(bob.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "좋은", "kind": "heard"}, {"text": "아침입니다", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}], "speaking": false, "not_translated": false}',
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

  test("a Bubble shows the pulsing Speaking cue while more of it may show, still for a reader who prefers reduced motion", () => {
    const speaking = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": [{"text": "좋은 아침입니다.", "kind": "heard"}], "spoken": [], "heard": [{"text": "good morning.", "kind": "heard"}], "speaking": true, "not_translated": false}',
    });
    const finished = next(speaking.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": [{"text": "좋은 아침입니다.", "kind": "heard"}, {"text": "시작할까요?", "kind": "heard"}], "spoken": [], "heard": [{"text": "good morning. shall we start?", "kind": "heard"}], "speaking": false, "not_translated": false}',
    });

    expect(cuesOn(speaking.screen, false)).toEqual([{ text: "• • •", animation: "speaking-cue 1.2s infinite" }]);
    expect(cuesOn(speaking.screen, true)).toEqual([{ text: "• • •" }]);
    expect(cuesOn(finished.screen, false)).toEqual([null]);
  });
});

describe("Saying I speak", () => {
  test("changing I speak from the menu tells the session, shows in the menu, and keeps the Bubbles shown as they were", () => {
    const shown = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });
    const opened = next(shown.screen, { kind: "menu_tapped" });
    const choosing = next(opened.screen, { kind: "menu_item_tapped", item: "i_speak" });

    const changed = next(choosing.screen, { kind: "speaks_chosen", language: "eng_Latn" });

    expect(choosing.screen).toMatchObject({ menu: "i_speak" });
    assertInSession(changed.screen);
    expect(changed.screen.menu).toBe("items");
    expect(menuItems(changed.screen).find(({ item }) => item === "i_speak")?.value).toBe("English");
    expect(feedOf(changed.screen)).toEqual(["좋은 아침"]);
    expect(changed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
    ]);
  });
});

describe("The session's languages", () => {
  test("the feed notes each change of the Source languages where it came, and nothing when they stay", () => {
    const alone = toldLanguages(readyToRecord().screen, ["eng_Latn"], 1);
    const before = next(alone.screen, { kind: "message_arrived", text: bubbleSent(0, "good morning") });
    const joined = toldLanguages(before.screen, ["eng_Latn", "kor_Hang"], 2, "kor_Hang");
    const another = toldLanguages(joined.screen, ["eng_Latn", "kor_Hang"], 3, "eng_Latn");
    const after = next(another.screen, { kind: "message_arrived", text: bubbleSent(1, "shall we") });

    expect(feedOf(after.screen)).toEqual([
      "good morning",
      "Someone joined, speaking 한국어 · now translating 한국어",
      "shall we",
    ]);
  });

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
      text: '{"kind": "bubble", "id": 4, "voice": 2, "translated": [{"text": "네", "kind": "heard"}], "spoken": [{"text": "좋아요", "kind": "heard"}], "heard": [], "speaking": false, "not_translated": false}',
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

  test("closing the naming card names no one", () => {
    const tapped = next(showingVoice2().screen, { kind: "bubble_tapped", bubble: 4 });
    const closed = next(tapped.screen, { kind: "naming_closed" });

    expect(cardOn(closed.screen)).toBeNull();
    expect(closed.effects).toEqual([]);
  });
});

describe("Voices that can't be read", () => {
  test("the Host's feed says no one will be recognised or remembered this time", () => {
    const joined = next(hostJoining().screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    });
    const told = next(joined.screen, { kind: "message_arrived", text: '{"kind": "voices_not_read"}' });
    const later = next(told.screen, { kind: "message_arrived", text: bubbleSent(0, "good morning") });

    expect(feedOf(later.screen)).toEqual([
      "Voices couldn't be loaded, so no one will be recognised or remembered this time",
      "good morning",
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

describe("Every screen a Phone page showed", () => {
  // A Bubble of `words`, numbered `id`, as a Phone is sent it.
  const bubble = (id: number, words: string) =>
    ({
      kind: "bubble",
      id,
      voice: 1,
      translated: [{ text: words, kind: "heard" }],
      spoken: [],
      heard: [{ text: words, kind: "heard" }],
      speaking: false,
      not_translated: false,
    }) as const;

  test("a page let in by its first message shows a corrected Bubble highlighted for its 2 seconds, and then not", () => {
    const shownAt = screensShown(
      [
        { at: 0, message: { kind: "guests_phone", audio_path: "/audio" } },
        { at: 1, message: bubble(0, "좋은") },
        { at: 3, message: { kind: "corrected", lines: [], bubbles: [0] } },
      ],
      false,
    );
    const highlighted = (at: number) => {
      const screen = shownAt(at);
      return screen.kind === "in_session" ? [...screen.highlightedBubbles.keys()] : null;
    };

    expect([2.9, 3, 4.9, 5].map(highlighted)).toEqual([[], [0], [0], []]);
  });
});
