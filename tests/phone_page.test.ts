// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  feedShown,
  headerShown,
  next,
  notTranslatedMark,
  opened,
  type Screen,
  type Step,
  screensShown,
  speakingCue,
} from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Host's page, after tapping to start a session, waiting for the Front desk's answer.
function hostStarting() {
  return next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", ownerPass: "owner-pass-1" });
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

// A Guest's page, told the session is ready, choosing what it speaks.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  const invited = opened(
    "https://voicewell.test/?session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1",
    deviceLanguages,
  );
  return next(invited.screen, {
    kind: "message_arrived",
    text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
  });
}

// A Guest's page, joined speaking Korean, before anyone taps to record.
function readyToRecord() {
  return next(guestChoosing().screen, { kind: "join_tapped" });
}

// `screen` told the session's Spoken languages are `spoken`, with `here` Phones, as a Phone joined speaking
// `language`.
function toldLanguages(
  screen: Screen,
  spoken: readonly string[],
  here: number,
  language: string | null = null,
  yours = false,
) {
  return next(screen, {
    kind: "message_arrived",
    text: JSON.stringify({ kind: "session_languages", spoken, here, change: "joined", language, yours }),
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

// Each Bubble `screen` shows, in the order shown: its Temporary voice, its words in the Reading language, and the
// spoken words not yet translated, shown after them in grey.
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
        bubbles: [],
        names: new Map(),
        highlightedBubbles: new Map(),
        corrections: 0,
        recorder: { kind: "ready" },
        speaks: "eng_Latn",
        joined: true,
        spoken: [],
        here: 0,
        notes: [],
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

  test("a page opened from an Invite link joins the session with its invite", () => {
    const invited = guestJoining();

    const told = readyToRecord();

    expect(invited.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(invited.screen.kind).not.toBe("start");
    expect(told.screen).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      bubbles: [],
      names: new Map(),
      highlightedBubbles: new Map(),
      corrections: 0,
      recorder: { kind: "ready" },
      speaks: "kor_Hang",
      joined: true,
      spoken: [],
      here: 0,
      notes: [],
    });
  });
});

describe("Starting a session", () => {
  test("a session that can't start shows the Host why, and can be started again", () => {
    const started = next(opened(frontDesk, ["en"]).screen, { kind: "start_tapped", ownerPass: null });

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

    expect(failed.screen).toEqual({ kind: "start_failed", why: "No GPU is free right now.", speaks: "eng_Latn" });
    expect(failed.effects).toEqual([]);
    expect(unreached.screen).toEqual({
      kind: "start_failed",
      why: "Voicewell couldn't be reached. Please try again.",
      speaks: "eng_Latn",
    });
    expect(unreadable).toEqual({
      screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again.", speaks: "eng_Latn" },
      effects: [],
    });
    expect(next(failed.screen, { kind: "start_tapped", ownerPass: null }).effects).toEqual([
      { kind: "start_session", headers: {} },
    ]);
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
  test("the start screen's I speak grid starts in the device's language when it is readable, else in none", () => {
    const korean = opened(frontDesk, ["ko-KR", "en-US"]);
    const unreadable = opened(frontDesk, ["tlh"]);
    const chosen = next(unreadable.screen, { kind: "speaks_chosen", language: "spa_Latn" });

    expect(korean.screen).toEqual({ kind: "start", speaks: "kor_Hang" });
    // Never English by default: a device in no Reading language starts with none chosen.
    expect(unreadable.screen).toEqual({ kind: "start", speaks: null });
    expect(chosen.screen).toEqual({ kind: "start", speaks: "spa_Latn" });
  });

  test("a Guest's page starts in its device's language, else in the session's first Spoken language, and tells the session as it joins", () => {
    const french = guestChoosing(["fr-CA"]);
    const unreadable = toldLanguages(guestChoosing(["tlh"]).screen, ["kor_Hang", "zho_Hans"], 2);
    const joined = next(unreadable.screen, { kind: "join_tapped" });

    expect(french.screen).toMatchObject({ kind: "in_session", joined: false, speaks: "fra_Latn" });
    expect(unreadable.screen).toMatchObject({ kind: "in_session", joined: false, speaks: "kor_Hang" });
    expect(joined.screen).toMatchObject({ joined: true, speaks: "kor_Hang" });
    expect(joined.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "kor_Hang" } },
    ]);
  });

  test("changing I speak in a session tells the session, and keeps the Bubbles shown as they were", () => {
    const shown = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });

    const changed = next(shown.screen, { kind: "speaks_chosen", language: "eng_Latn" });

    expect(changed.screen).toMatchObject({ speaks: "eng_Latn" });
    expect(feedOf(changed.screen)).toEqual(["좋은 아침"]);
    expect(changed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
    ]);
  });
});

describe("The session's languages", () => {
  test("the header's tag says Transcribing with one Spoken language and Translating once another joins", () => {
    const english = next(guestChoosing(["en-US"]).screen, { kind: "join_tapped" });
    const alone = toldLanguages(english.screen, ["eng_Latn"], 1);
    const joined = toldLanguages(alone.screen, ["eng_Latn", "kor_Hang"], 2, "kor_Hang");

    expect(headerOf(alone.screen)).toEqual({ tag: "Transcribing · English", here: "1 here" });
    expect(headerOf(joined.screen)).toEqual({ tag: "Translating · English ⇄ 한국어", here: "2 here" });
  });

  test("the header's tag says Translating, naming its language too, to a reader of another than the one Spoken", () => {
    const korean = toldLanguages(readyToRecord().screen, ["eng_Latn"], 2);
    const spanishReader = next(guestChoosing(["es-ES"]).screen, { kind: "join_tapped" });
    const spanish = toldLanguages(spanishReader.screen, ["eng_Latn", "kor_Hang"], 3);

    expect(headerOf(korean.screen)).toEqual({ tag: "Translating · English ⇄ 한국어", here: "2 here" });
    expect(headerOf(spanish.screen)).toEqual({ tag: "Translating · English ⇄ 한국어 ⇄ Español", here: "3 here" });
  });

  test("the feed notes each change of the Spoken languages where it came, and nothing when they stay", () => {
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

// The header `screen` shows, or null outside a session.
function headerOf(screen: Screen) {
  return screen.kind === "in_session" ? headerShown(screen) : null;
}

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
