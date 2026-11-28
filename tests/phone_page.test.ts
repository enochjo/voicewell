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
    expect(sentIn.screen).not.toEqual({ kind: "ready" });
    expect(told).toEqual({ screen: { kind: "ready" }, effects: [] });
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
    expect(told.screen).toEqual({ kind: "ready" });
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
