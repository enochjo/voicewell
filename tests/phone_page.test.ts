// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { bubbleLook, lineLook, next, opened, type Screen, type Step, voiceShown } from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Host's page, after tapping to start a session, waiting for the Front desk's answer.
function hostStarting() {
  return next(opened(frontDesk).screen, { kind: "start_tapped", ownerPass: "owner-pass-1" });
}

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return next(hostStarting().screen, {
    kind: "front_desk_answered",
    status: 200,
    text: '{"kind": "way_in", "session_address": "https://session.voicewell.test", "host_pass": "host-pass-1"}',
  });
}

// A Guest's page, opened from an Invite link, before it is told the session is ready.
function guestJoining() {
  return opened("https://voicewell.test/?session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1");
}

// A Guest's page, told the session is ready, before anyone taps to record.
function readyToRecord() {
  return next(guestJoining().screen, {
    kind: "message_arrived",
    text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
  });
}

// Each line `screen` shows, in the order shown: a Saved line's Temporary voice and words, or a Live line's final words
// and those that may still change, shown with no voice.
function linesOn(screen: Screen) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.lines.map((line) =>
    line.kind === "line_saved" ? [line.voice, line.words] : ["live", line.final, line.provisional],
  );
}

// Each Bubble `screen` shows, in the order shown: its Temporary voice, its words in the Reading language, and the
// spoken words not yet translated, shown after them in grey.
function bubblesOn(screen: Screen) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, bubble.translated, bubble.spoken]);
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
    expect(told).toEqual({
      screen: {
        kind: "in_session",
        audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
        lines: [],
        bubbles: [],
        readsBubbles: false,
        names: new Map(),
        highlighted: new Map(),
        highlightedBubbles: new Map(),
        corrections: 0,
        recorder: { kind: "ready" },
      },
      effects: [],
    });
  });

  test("a page opened from an Invite link joins the session with its invite", () => {
    const invited = guestJoining();

    const told = readyToRecord();

    expect(invited.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(invited.screen).not.toEqual({ kind: "start" });
    expect(told.screen).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      lines: [],
      bubbles: [],
      readsBubbles: false,
      names: new Map(),
      highlighted: new Map(),
      highlightedBubbles: new Map(),
      corrections: 0,
      recorder: { kind: "ready" },
    });
  });

  test("a page the session doesn't let in says its link doesn't let it in, and can start a session instead", () => {
    const refused = next(guestJoining().screen, {
      kind: "connection_closed",
      connection: "text",
      closed: "NOT_LET_IN",
    });

    expect(refused).toEqual({
      screen: { kind: "session_lost", why: "This link doesn't let you into the session." },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(next(refused.screen, { kind: "start_tapped", ownerPass: null }).effects).toEqual([
      { kind: "start_session", headers: {} },
    ]);
  });
});

describe("Starting a session", () => {
  test("a session that can't start shows the Host why, and can be started again", () => {
    const started = next(opened(frontDesk).screen, { kind: "start_tapped", ownerPass: null });

    const failed = next(started.screen, {
      kind: "front_desk_answered",
      status: 200,
      text: '{"kind": "start_failed", "why": "No GPU is free right now. Please try again later."}',
    });
    const unreached = next(started.screen, { kind: "front_desk_unreached" });
    const unreadable = next(started.screen, {
      kind: "front_desk_answered",
      status: 502,
      text: "<html>Bad Gateway</html>",
    });

    expect(failed.screen).toEqual({ kind: "start_failed", why: "No GPU is free right now. Please try again later." });
    expect(failed.effects).toEqual([]);
    expect(unreached.screen).toEqual({ kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." });
    expect(unreadable).toEqual({
      screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." },
      effects: [],
    });
    expect(next(failed.screen, { kind: "start_tapped", ownerPass: null }).effects).toEqual([
      { kind: "start_session", headers: {} },
    ]);
  });
});

describe("Recording", () => {
  test("tapping to record asks for the mic's raw audio at its own rate, and nothing is recorded before the tap", () => {
    const ready = readyToRecord();

    const tapped = next(ready.screen, { kind: "record_tapped" });

    expect(ready.effects).toEqual([]);
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
  });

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

describe("Showing Saved lines", () => {
  test("the page shows Saved lines in order as they arrive", () => {
    const first = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "good morning everyone", "said_at": 1.25, "live_line": 0}',
    });
    const second = next(first.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 2, "voice": 2, "words": "sounds good", "said_at": 12, "live_line": 2}',
    });
    // Saved after Bob's line, though Ann said it before.
    const earlier = next(second.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 1, "words": "shall we start", "said_at": 6.5, "live_line": 1}',
    });

    expect(linesOn(first.screen)).toEqual([[1, "good morning everyone"]]);
    expect(linesOn(second.screen)).toEqual([
      [1, "good morning everyone"],
      [2, "sounds good"],
    ]);
    expect(linesOn(earlier.screen)).toEqual([
      [1, "good morning everyone"],
      [1, "shall we start"],
      [2, "sounds good"],
    ]);
    expect([first, second, earlier].map((step) => step.effects)).toEqual([[], [], []]);
  });
});

describe("Changing a Saved line's voice", () => {
  test("a shown Saved line's voice changes on the message, its words and place unchanged", () => {
    const first = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "yes", "said_at": 1, "live_line": 0}',
    });
    const second = next(first.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 2, "words": "so the plan is simple", "said_at": 8, "live_line": 1}',
    });
    const third = next(second.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 2, "voice": 3, "words": "sounds good", "said_at": 12, "live_line": 2}',
    });

    const changed = next(third.screen, {
      kind: "message_arrived",
      text: '{"kind": "voice_changed", "was": 1, "voice": 2}',
    });

    expect(linesOn(changed.screen)).toEqual([
      [2, "yes"],
      [2, "so the plan is simple"],
      [3, "sounds good"],
    ]);
    expect(changed.effects).toEqual([]);
  });
});

describe("Naming a voice", () => {
  test("a voice's Voice name shows in place of its number on its Saved lines and Bubbles, the last name told", () => {
    const saved = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "good morning", "said_at": 1, "live_line": 0}',
    });
    const named = next(saved.screen, {
      kind: "message_arrived",
      text: '{"kind": "voice_named", "voice": 1, "name": "Bob"}',
    });
    const renamed = next(named.screen, {
      kind: "message_arrived",
      text: '{"kind": "voice_named", "voice": 1, "name": "Ann"}',
    });

    expect(
      [saved, named, renamed].map((step) => step.screen.kind === "in_session" && voiceShown(step.screen, 1)),
    ).toEqual(["Voice 1", "Bob", "Ann"]);
    expect(renamed.screen.kind === "in_session" && voiceShown(renamed.screen, 2)).toBe("Voice 2");
    // A Bubble shows no voice until its first Saved line.
    expect(renamed.screen.kind === "in_session" && voiceShown(renamed.screen, 0)).toBe("");
    expect(renamed.effects).toEqual([]);
  });
});

describe("Highlighting a correction", () => {
  // A Guest's page showing two of Ann's lines, the second credited to a voice of its own.
  function twoLines() {
    const first = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "so the plan is simple", "said_at": 1, "live_line": 0}',
    });
    return next(first.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 3, "words": "then we tell everyone", "said_at": 14, "live_line": 1}',
    });
  }

  // The second line re-credited to Ann's voice, and the page told it was a correction.
  function corrected(screen: Screen) {
    const resent = next(screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 1, "words": "then we tell everyone", "said_at": 14, "live_line": 1}',
    });
    return next(resent.screen, { kind: "message_arrived", text: '{"kind": "corrected", "lines": [1], "bubbles": []}' });
  }

  // The look of each line `screen` shows, for a reader who doesn't prefer reduced motion.
  function looks(screen: Screen) {
    return screen.kind === "in_session" ? screen.lines.map((line) => lineLook(screen, line, false)) : [];
  }

  test("a corrected line is highlighted for about 2 seconds, then not", () => {
    const told = corrected(twoLines().screen);

    expect(linesOn(told.screen)).toEqual([
      [1, "so the plan is simple"],
      [1, "then we tell everyone"],
    ]);
    const [plain, highlighted] = looks(told.screen);
    expect(plain?.backgroundColor).toBeUndefined();
    expect(highlighted?.backgroundColor).toBeDefined();
    expect(highlighted?.transition).toBeDefined();
    expect(told.effects).toEqual([{ kind: "highlight_for", seconds: 2, correction: 1 }]);

    const over = next(told.screen, { kind: "highlight_over", correction: 1 });

    expect(looks(over.screen)).toEqual([plain, plain]);
    expect(over.effects).toEqual([]);
  });

  test("a Bubble a correction changed is highlighted as a corrected line is, then not", () => {
    const shown = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": "좋은 아침입니다", "spoken": "", "heard": "good morning"}',
    });
    const told = next(shown.screen, {
      kind: "message_arrived",
      text: '{"kind": "corrected", "lines": [], "bubbles": [0]}',
    });
    const bubbleLooks = (screen: Screen) =>
      screen.kind === "in_session" ? screen.bubbles.map((bubble) => bubbleLook(screen, bubble, false)) : [];

    const [plain] = bubbleLooks(shown.screen);
    expect(plain?.backgroundColor).toBeUndefined();
    expect(bubbleLooks(told.screen)[0]?.backgroundColor).toBeDefined();
    expect(told.effects).toEqual([{ kind: "highlight_for", seconds: 2, correction: 1 }]);

    const over = next(told.screen, { kind: "highlight_over", correction: 1 });

    expect(bubbleLooks(over.screen)).toEqual([plain]);
  });
});

describe("Showing Live lines", () => {
  test("a Live line shows listening dots, then its final words apart from those that may change, until its Saved line replaces it", () => {
    const saved = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "good morning everyone", "said_at": 1.25, "live_line": 0}',
    });
    const listening = next(saved.screen, {
      kind: "message_arrived",
      text: '{"kind": "live_line", "id": 1, "final": "", "provisional": "", "said_at": 6.5}',
    });
    const heard = next(listening.screen, {
      kind: "message_arrived",
      text: '{"kind": "live_line", "id": 1, "final": "", "provisional": "shall we", "said_at": 6.5}',
    });
    const final = next(heard.screen, {
      kind: "message_arrived",
      text: '{"kind": "live_line", "id": 1, "final": "shall we start", "provisional": "now", "said_at": 6.5}',
    });
    const replaced = next(final.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 1, "words": "shall we start", "said_at": 6.5, "live_line": 1}',
    });

    expect(linesOn(listening.screen)).toEqual([
      [1, "good morning everyone"],
      ["live", "", ""],
    ]);
    expect(linesOn(heard.screen)).toEqual([
      [1, "good morning everyone"],
      ["live", "", "shall we"],
    ]);
    expect(linesOn(final.screen)).toEqual([
      [1, "good morning everyone"],
      ["live", "shall we start", "now"],
    ]);
    expect(linesOn(replaced.screen)).toEqual([
      [1, "good morning everyone"],
      [1, "shall we start"],
    ]);
    expect([listening, heard, final, replaced].map((step) => step.effects)).toEqual([[], [], [], []]);
  });
});

describe("Showing Bubbles", () => {
  test("a Bubble shows its words, a later one with its id replaces it in place, and it goes when it ends", () => {
    const ann = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": "좋은", "spoken": "", "heard": "good"}',
    });
    const bob = next(ann.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": "네", "spoken": "", "heard": "yes"}',
    });
    const grown = next(bob.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": "좋은 아침입니다", "spoken": "", "heard": "good morning"}',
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

  test("a translated Bubble keeps its newest spoken words not yet translated, and the English behind its translation, to show beneath it", () => {
    const told = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": "좋은 아침입니다", "spoken": "shall we start", "heard": "good morning"}',
    });

    expect(bubblesOn(told.screen)).toEqual([[1, "좋은 아침입니다", "shall we start"]]);
    expect(told.screen.kind === "in_session" && told.screen.bubbles.map((bubble) => bubble.heard)).toEqual([
      "good morning",
    ]);
  });

  test("a page sent a Bubble keeps showing Bubbles, not lines, once every Bubble has ended", () => {
    const lined = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "good morning", "said_at": 1.25, "live_line": 0}',
    });
    const bubbled = next(lined.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": "좋은 아침입니다", "spoken": "", "heard": "good morning"}',
    });
    const ended = next(bubbled.screen, { kind: "message_arrived", text: '{"kind": "bubble_ended", "id": 0}' });

    const readsBubbles = (step: Step) => step.screen.kind === "in_session" && step.screen.readsBubbles;
    expect([lined, bubbled, ended].map(readsBubbles)).toEqual([false, true, true]);
    expect(bubblesOn(ended.screen)).toEqual([]);
  });
});
