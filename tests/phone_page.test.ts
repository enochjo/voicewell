// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { next, opened } from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

describe("Joining a session", () => {
  test("the page shows the session is ready when it is told so", () => {
    const started = next(opened(frontDesk).screen, { kind: "start_tapped" });
    const sentIn = next(started.screen, {
      kind: "front_desk_answered",
      answer: { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" },
    });

    const told = next(sentIn.screen, {
      kind: "message_arrived",
      text: '{"kind":"hosts_phone","invite":"invite-1","audio_path":"/phone/audio?key=audio-key-1"}',
    });

    expect(started.effects).toEqual([{ kind: "start_session" }]);
    expect(sentIn.effects).toEqual([
      { kind: "connect", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
    ]);
    expect(sentIn.screen.kind).not.toBe("ready");
    expect(told).toEqual({
      screen: { kind: "ready", audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1" },
      effects: [],
    });
  });

  test("a page opened from an Invite link joins the session with its invite", () => {
    const invited = opened(
      "https://voicewell.test/?session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1",
    );

    const told = next(invited.screen, {
      kind: "message_arrived",
      text: '{"kind":"guests_phone","audio_path":"/phone/audio?key=audio-key-2"}',
    });

    expect(invited.effects).toEqual([
      { kind: "connect", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(invited.screen).not.toEqual({ kind: "start" });
    expect(told.screen).toEqual({
      kind: "ready",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
    });
  });
});

describe("Starting a session", () => {
  test("a session that can't start shows the Host why, and can be started again", () => {
    const started = next(opened(frontDesk).screen, { kind: "start_tapped" });

    const failed = next(started.screen, {
      kind: "front_desk_answered",
      answer: { kind: "start_failed", why: "No GPU is free right now. Please try again later." },
    });
    const unreached = next(started.screen, { kind: "front_desk_unreached" });

    expect(failed.screen).toEqual({ kind: "start_failed", why: "No GPU is free right now. Please try again later." });
    expect(failed.effects).toEqual([]);
    expect(unreached.screen).toEqual({ kind: "start_failed", why: "Voicewell couldn't be reached. Please try again." });
    expect(next(failed.screen, { kind: "start_tapped" }).effects).toEqual([{ kind: "start_session" }]);
  });
});

// A Guest's page, told the session is ready, before anyone taps to record.
function readyToRecord() {
  const invited = opened(
    "https://voicewell.test/?session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1",
  );
  return next(invited.screen, {
    kind: "message_arrived",
    text: '{"kind":"guests_phone","audio_path":"/phone/audio?key=audio-key-2"}',
  });
}

describe("Recording", () => {
  test("tapping to record asks for the mic's raw audio at its own rate, and nothing is recorded before the tap", () => {
    const ready = readyToRecord();

    const tapped = next(ready.screen, { kind: "record_tapped" });

    expect(ready.effects).toEqual([]);
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
  });

  test("the session is told the Phone's own rate and clock before any audio, and each stretch heard is numbered on from the tap", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });

    const started = next(tapped.screen, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = next(started.screen, { kind: "mic_heard", samples: Float32Array.of(0, 0, 0) });
    const second = next(first.screen, { kind: "mic_heard", samples: Float32Array.of(0, 0) });

    expect(started.effects).toEqual([
      { kind: "tell_session", message: { kind: "tapped_to_record", rate: 44100, at: 12.5 } },
    ]);
    expect(first.effects).toEqual([{ kind: "send_audio", firstSample: 0, samples: Int16Array.of(0, 0, 0) }]);
    expect(second.effects).toEqual([{ kind: "send_audio", firstSample: 3, samples: Int16Array.of(0, 0) }]);
  });

  test("what the mic hears is sent as whole numbers, its full scale being 32768, and louder is held at full scale", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const heard = next(started.screen, { kind: "mic_heard", samples: Float32Array.of(0.5, -0.25, -1, 1, 1.5, -1.5) });

    expect(heard.effects).toEqual([
      { kind: "send_audio", firstSample: 0, samples: Int16Array.of(16384, -8192, -32768, 32767, 32767, -32768) },
    ]);
  });

  test("a timing check is answered at once with the time on the Phone's own clock", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const checked = next(started.screen, {
      kind: "recorder_message_arrived",
      text: JSON.stringify({ kind: "timing_check", number: 7 }),
      at: 4.25,
    });

    expect(checked).toEqual({
      screen: started.screen,
      effects: [{ kind: "tell_session", message: { kind: "timing_check_answered", number: 7, at: 4.25 } }],
    });
  });

  test("recording that can't start, such as when the person refuses the mic, leaves the session ready to tap again", () => {
    const ready = readyToRecord();
    const tapped = next(ready.screen, { kind: "record_tapped" });

    const failed = next(tapped.screen, { kind: "recorder_failed" });

    expect(failed).toEqual({ screen: ready.screen, effects: [] });
  });
});
