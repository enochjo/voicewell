// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { next, opened } from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Host's page, after tapping to start a session, waiting for the Front desk's answer.
function hostStarting() {
  return next(opened(frontDesk).screen, { kind: "start_tapped" });
}

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return next(hostStarting().screen, {
    kind: "front_desk_answered",
    answer: { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" },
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
    message: { kind: "guests_phone", audio_path: "/phone/audio?key=audio-key-2" },
  });
}

describe("Joining a session", () => {
  test("the page shows the session is ready when it is told so", () => {
    const started = hostStarting();
    const sentIn = hostJoining();

    const told = next(sentIn.screen, {
      kind: "message_arrived",
      message: { kind: "hosts_phone", invite: "invite-1", audio_path: "/phone/audio?key=audio-key-1" },
    });

    expect(started.effects).toEqual([{ kind: "start_session" }]);
    expect(sentIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
    ]);
    expect(sentIn.screen.kind).not.toBe("ready");
    expect(told).toEqual({
      screen: { kind: "ready", audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1" },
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
      kind: "ready",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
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
    expect(next(refused.screen, { kind: "start_tapped" }).effects).toEqual([{ kind: "start_session" }]);
  });

  test("a page whose connection to the session drops says it was lost, and can start a session again", () => {
    const dropped = next(hostJoining().screen, { kind: "connection_closed", connection: "text", closed: "DROPPED" });

    expect(dropped).toEqual({
      screen: { kind: "session_lost", why: "The connection to the session was lost. Please try again." },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(next(dropped.screen, { kind: "start_tapped" }).effects).toEqual([{ kind: "start_session" }]);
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
    const second = next(first.screen, { kind: "mic_heard", samples: Float32Array.of(0, 1) });

    expect(started.effects).toEqual([
      { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", rate: 44100, at: 12.5 } },
    ]);
    expect(first.effects).toEqual([
      { kind: "send_audio", connection: "audio", firstSample: 0, samples: Float32Array.of(0.5, 0, -0.25) },
    ]);
    expect(second.effects).toEqual([
      { kind: "send_audio", connection: "audio", firstSample: 3, samples: Float32Array.of(0, 1) },
    ]);
  });

  test("a timing check is answered at once with the time on the Phone's own clock", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const checked = next(started.screen, {
      kind: "recorder_message_arrived",
      message: { kind: "timing_check", number: 7 },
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
});
