// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  bubbleLook,
  next,
  opened,
  type Screen,
  type Step,
  voiceShown,
  wordsBeneath,
} from "../phone_page/src/pure_piece";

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

// Each Bubble `screen` shows, in the order shown: its Temporary voice, its words in the Reading language, and the
// spoken words not yet translated, shown after them in grey.
function bubblesOn(screen: Screen) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly { readonly text: string }[]): string {
  return words.map((word) => word.text).join(" ");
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
        bubbles: [],
        names: new Map(),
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
      bubbles: [],
      names: new Map(),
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
      text: '{"kind": "start_failed", "why": "No GPU is free right now."}',
    });
    const unreached = next(started.screen, { kind: "front_desk_unreached" });
    const unreadable = next(started.screen, {
      kind: "front_desk_answered",
      status: 502,
      text: "<html>Bad Gateway</html>",
    });

    expect(failed.screen).toEqual({ kind: "start_failed", why: "No GPU is free right now." });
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

describe("Naming a voice", () => {
  test("a voice's Voice name shows in place of its number on its Bubbles, the last name told", () => {
    const saved = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}], "spoken": [], "heard": []}',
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
  test("a Bubble a correction changed is highlighted for about 2 seconds, then not", () => {
    const shown = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "좋은", "kind": "heard"}, {"text": "아침입니다", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}]}',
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

describe("Showing Bubbles", () => {
  test("the page shows Bubbles from the first, and nothing of the lines it is sent", () => {
    const ready = readyToRecord();
    const lines = [
      '{"kind": "live_line", "id": 0, "final": [{"text": "good", "kind": "heard"}], "provisional": [{"text": "morning", "kind": "heard"}], "said_at": 1}',
      '{"kind": "line_saved", "id": 0, "voice": 1, "words": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}], "said_at": 1, "live_line": 0}',
      '{"kind": "voice_changed", "was": 1, "voice": 2}',
      '{"kind": "live_line", "id": 1, "final": [], "provisional": [], "said_at": 3}',
      '{"kind": "live_line_ended", "id": 1}',
    ];

    const sentLines = lines.reduce((step, text) => next(step.screen, { kind: "message_arrived", text }), ready);
    const bubble = next(sentLines.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 2, "translated": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}], "spoken": [], "heard": []}',
    });

    expect(sentLines).toEqual(ready);
    expect(bubblesOn(bubble.screen)).toEqual([[2, "good morning", ""]]);
  });

  test("a Bubble shows its words, a later one with its id replaces it in place, and it goes when it ends", () => {
    const ann = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": [{"text": "좋은", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}]}',
    });
    const bob = next(ann.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": [{"text": "네", "kind": "heard"}], "spoken": [], "heard": [{"text": "yes", "kind": "heard"}]}',
    });
    const grown = next(bob.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "좋은", "kind": "heard"}, {"text": "아침입니다", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}]}',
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
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "좋은", "kind": "heard"}, {"text": "아침입니다", "kind": "heard"}], "spoken": [{"text": "shall", "kind": "heard"}, {"text": "we", "kind": "heard"}, {"text": "start", "kind": "heard"}], "heard": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}]}',
    });

    expect(bubblesOn(told.screen)).toEqual([[1, "좋은 아침입니다", "shall we start"]]);
    expect(told.screen.kind === "in_session" && told.screen.bubbles.map((bubble) => text(bubble.heard))).toEqual([
      "good morning",
    ]);
  });

  test("a Bubble read as heard shows nothing beneath it, and a translated one the words heard behind it", () => {
    const heard = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}], "spoken": [{"text": "everyone", "kind": "heard"}], "heard": []}',
    });
    const translated = next(heard.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": [{"text": "좋은", "kind": "heard"}, {"text": "아침입니다", "kind": "heard"}], "spoken": [], "heard": [{"text": "good", "kind": "heard"}, {"text": "morning", "kind": "heard"}]}',
    });

    expect(
      translated.screen.kind === "in_session" &&
        translated.screen.bubbles.map((bubble) => {
          const beneath = wordsBeneath(bubble);
          return beneath === null ? null : text(beneath);
        }),
    ).toEqual([null, "good morning"]);
  });
});
