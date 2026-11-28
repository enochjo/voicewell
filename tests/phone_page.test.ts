// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import { firstScreen, next } from "../phone_page/src/pure_piece";

describe("Joining a session", () => {
  test("the page shows the session is ready when it is told so", () => {
    const started = next(firstScreen, { kind: "start_tapped" });
    const sentIn = next(started.screen, {
      kind: "front_desk_answered",
      answer: { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" },
    });

    const told = next(sentIn.screen, { kind: "message_arrived", text: '{"kind":"session_ready"}' });

    expect(started.effects).toEqual([{ kind: "start_session" }]);
    expect(sentIn.effects).toEqual([
      { kind: "connect", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
    ]);
    expect(sentIn.screen).not.toEqual({ kind: "ready" });
    expect(told.screen).toEqual({ kind: "ready" });
  });
});

describe("Starting a session", () => {
  test("a session that can't start shows the Host why, and can be started again", () => {
    const started = next(firstScreen, { kind: "start_tapped" });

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
