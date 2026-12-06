// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { lineLook, next, opened, type Screen, type Step } from "../phone_page/src/pure_piece";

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
        highlighted: new Map(),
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
      highlighted: new Map(),
      corrections: 0,
      recorder: { kind: "ready" },
    });
  });

  test("a message the page can't read is ignored", () => {
    const joining = guestJoining();

    const notJson = next(joining.screen, { kind: "message_arrived", text: "guests_phone" });
    const fieldMissing = next(joining.screen, { kind: "message_arrived", text: '{"kind": "guests_phone"}' });
    const unknownKind = next(joining.screen, {
      kind: "message_arrived",
      text: '{"kind": "talk_louder", "audio_path": "/phone/audio?key=audio-key-2"}',
    });

    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const recording = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });
    const notWhole = next(recording.screen, {
      kind: "recorder_message_arrived",
      text: '{"kind": "timing_check", "number": 7.5}',
      at: 4.25,
    });
    const extraField = next(recording.screen, {
      kind: "recorder_message_arrived",
      text: '{"kind": "timing_check", "number": 7, "at": 4}',
      at: 4.25,
    });

    expect(notJson).toEqual({ screen: joining.screen, effects: [] });
    expect(fieldMissing).toEqual({ screen: joining.screen, effects: [] });
    expect(unknownKind).toEqual({ screen: joining.screen, effects: [] });
    expect(notWhole).toEqual({ screen: recording.screen, effects: [] });
    expect(extraField).toEqual({ screen: recording.screen, effects: [] });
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

  test("a page whose connection to the session drops says it was lost, and can start a session again", () => {
    const dropped = next(hostJoining().screen, { kind: "connection_closed", connection: "text", closed: "DROPPED" });

    expect(dropped).toEqual({
      screen: { kind: "session_lost", why: "The connection to the session was lost. Please try again." },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(next(dropped.screen, { kind: "start_tapped", ownerPass: null }).effects).toEqual([
      { kind: "start_session", headers: {} },
    ]);
  });
});

describe("Starting a session", () => {
  test("a page opened with the Owner pass after # keeps it and takes it out of the address", () => {
    const openedWithPass = opened("https://voicewell.test/#owner=owner-pass-1");

    expect(openedWithPass).toEqual({
      screen: { kind: "start" },
      effects: [{ kind: "keep_owner_pass", ownerPass: "owner-pass-1", address: "https://voicewell.test/" }],
    });
    expect(opened(frontDesk)).toEqual({ screen: { kind: "start" }, effects: [] });
  });

  test("the ask to start a session carries the Owner pass the page keeps", () => {
    const started = next(opened(frontDesk).screen, { kind: "start_tapped", ownerPass: "owner-pass-1" });

    expect(started).toEqual({
      screen: { kind: "starting" },
      effects: [{ kind: "start_session", headers: { "Owner-Pass": "owner-pass-1" } }],
    });
  });

  test("a start the Front desk refuses says sessions start only by invitation for now, and can be tried again", () => {
    const started = next(opened(frontDesk).screen, { kind: "start_tapped", ownerPass: null });

    const refused = next(started.screen, { kind: "front_desk_answered", status: 401, text: "" });

    expect(refused).toEqual({
      screen: { kind: "start_failed", why: "Sessions can only be started by invitation for now." },
      effects: [],
    });
    expect(next(refused.screen, { kind: "start_tapped", ownerPass: null }).screen).toEqual({ kind: "starting" });
  });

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

  test("a sound past the mic's full scale is sent clipped, not wrapped round", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const loud = next(started.screen, { kind: "mic_heard", samples: Float32Array.of(1, 1.5, -1, -2) });

    // Full scale up is 32767 (0x7FFF), full scale down -32768 (0x8000), and nothing goes past either.
    expect(doneWithBytes(loud)).toEqual([
      {
        kind: "send_audio",
        connection: "audio",
        frame: [0, 0, 0, 0, 0xff, 0x7f, 0xff, 0x7f, 0x00, 0x80, 0x00, 0x80],
      },
    ]);
  });

  test("a timing check is answered at once with the time on the Phone's own clock", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const checked = next(started.screen, {
      kind: "recorder_message_arrived",
      text: '{"kind": "timing_check", "number": 7}',
      at: 4.25,
    });

    expect(checked).toEqual({
      screen: started.screen,
      effects: [
        {
          kind: "tell_session",
          connection: "audio",
          message: { kind: "timing_check_answered", number: 7, at: 4.25 },
        },
      ],
    });
  });

  test("recording that can't start, such as when the person refuses the mic, leaves the session ready to tap again", () => {
    const ready = readyToRecord();
    const tapped = next(ready.screen, { kind: "record_tapped" });

    const failed = next(tapped.screen, { kind: "recorder_failed" });

    expect(failed).toEqual({ screen: ready.screen, effects: [] });
  });

  test("a recorder started after the session was lost is let go, mic and all, even once the person tapped to start again", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const lost = next(tapped.screen, { kind: "connection_closed", connection: "text", closed: "DROPPED" });
    const startingAgain = next(lost.screen, { kind: "start_tapped", ownerPass: null });

    const started = next(lost.screen, { kind: "recorder_started", rate: 48000, at: 3 });
    const startedLater = next(startingAgain.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    expect(lost.effects).toEqual([{ kind: "let_go", connection: "text" }]);
    expect(started).toEqual({ screen: lost.screen, effects: [{ kind: "let_go", connection: "audio" }] });
    expect(startedLater).toEqual({ screen: startingAgain.screen, effects: [{ kind: "let_go", connection: "audio" }] });
  });

  test("a recorder that fails to start after the session was lost changes nothing, even once the person tapped to start again", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const lost = next(tapped.screen, { kind: "connection_closed", connection: "text", closed: "DROPPED" });
    const startingAgain = next(lost.screen, { kind: "start_tapped", ownerPass: null });

    const failed = next(lost.screen, { kind: "recorder_failed" });
    const failedLater = next(startingAgain.screen, { kind: "recorder_failed" });

    expect(failed).toEqual({ screen: lost.screen, effects: [] });
    expect(failedLater).toEqual({ screen: startingAgain.screen, effects: [] });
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

  test("lines stay shown through tapping to record", () => {
    const shown = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 0, "voice": 1, "words": "good morning everyone", "said_at": 1.25, "live_line": 0}',
    });

    const tapped = next(shown.screen, { kind: "record_tapped" });
    const failed = next(tapped.screen, { kind: "recorder_failed" });
    const tappedAgain = next(failed.screen, { kind: "record_tapped" });
    const started = next(tappedAgain.screen, { kind: "recorder_started", rate: 48000, at: 3 });
    const another = next(started.screen, {
      kind: "message_arrived",
      text: '{"kind": "line_saved", "id": 1, "voice": 1, "words": "shall we start", "said_at": 6.5, "live_line": 1}',
    });
    const heard = next(another.screen, { kind: "mic_heard", samples: Float32Array.of(0.5) });

    for (const step of [tapped, failed, tappedAgain, started]) {
      expect(linesOn(step.screen)).toEqual([[1, "good morning everyone"]]);
    }
    expect(linesOn(heard.screen)).toEqual([
      [1, "good morning everyone"],
      [1, "shall we start"],
    ]);
    // The recorder numbers its stretches on from the tap, as though no line had arrived.
    expect(doneWithBytes(heard)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0, 0, 0, 0, 0x00, 0x40] },
    ]);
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

  // The look of each line `screen` shows, for a reader who prefers reduced motion or not.
  function looks(screen: Screen, reducedMotion: boolean) {
    return screen.kind === "in_session" ? screen.lines.map((line) => lineLook(screen, line, reducedMotion)) : [];
  }

  test("a corrected line is highlighted for about 2 seconds, then not", () => {
    const told = corrected(twoLines().screen);

    expect(linesOn(told.screen)).toEqual([
      [1, "so the plan is simple"],
      [1, "then we tell everyone"],
    ]);
    const [plain, highlighted] = looks(told.screen, false);
    expect(plain?.backgroundColor).toBeUndefined();
    expect(highlighted?.backgroundColor).toBeDefined();
    expect(highlighted?.transition).toBeDefined();
    expect(told.effects).toEqual([{ kind: "highlight_for", seconds: 2, correction: 1 }]);

    const over = next(told.screen, { kind: "highlight_over", correction: 1 });

    expect(looks(over.screen, false)).toEqual([plain, plain]);
    expect(over.effects).toEqual([]);
  });

  test("with reduced motion, a corrected line is still highlighted, without animation", () => {
    const told = corrected(twoLines().screen);

    const [plain, highlighted] = looks(told.screen, true);
    expect(highlighted?.backgroundColor).toEqual(looks(told.screen, false)[1]?.backgroundColor);
    expect(highlighted?.transition).toBeUndefined();
    expect(plain?.transition).toBeUndefined();
  });

  test("a line corrected again stays highlighted until 2 seconds after its last correction", () => {
    const first = corrected(twoLines().screen);
    const again = corrected(first.screen);

    const firstOver = next(again.screen, { kind: "highlight_over", correction: 1 });

    expect(looks(firstOver.screen, false)).toEqual(looks(again.screen, false));
    expect(again.effects).toEqual([{ kind: "highlight_for", seconds: 2, correction: 2 }]);
    const [plain] = looks(again.screen, false);
    expect(looks(next(firstOver.screen, { kind: "highlight_over", correction: 2 }).screen, false)).toEqual([
      plain,
      plain,
    ]);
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

  test("a Live line that ends with nothing final is shown no more", () => {
    const listening = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "live_line", "id": 0, "final": "", "provisional": "", "said_at": 1.5}',
    });

    const ended = next(listening.screen, { kind: "message_arrived", text: '{"kind": "live_line_ended", "id": 0}' });

    expect(linesOn(listening.screen)).toEqual([["live", "", ""]]);
    expect(linesOn(ended.screen)).toEqual([]);
  });
});
