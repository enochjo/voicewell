// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  bubbleLook,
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
  speakingCue,
  startLabel,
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

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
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

  test("a Bubble a correction changed shows as just corrected, and plain again once its time is over", () => {
    const shown = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "좋은") });
    const corrected = next(shown.screen, {
      kind: "message_arrived",
      text: '{"kind": "corrected", "lines": [0], "bubbles": [0]}',
    });
    assertInSession(corrected.screen);
    const over = next(corrected.screen, { kind: "highlight_over", correction: corrected.screen.corrections });

    assertInSession(shown.screen);
    assertInSession(over.screen);
    expect(bubbleLook(shown.screen, shown.screen.bubbles[0]!)).toBe("plain");
    expect(bubbleLook(corrected.screen, corrected.screen.bubbles[0]!)).toBe("corrected");
    expect(bubbleLook(over.screen, over.screen.bubbles[0]!)).toBe("plain");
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
