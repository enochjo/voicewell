// Watching, from its data half: what it shows of a played Test clip at a moment, read from a sample of what Watching
// sends the page, which scripts/check reads through the Watching file's one definition, so the Bench could have sent it.
import { describe, expect, test } from "vitest";
import sample from "../src/voicewell/bench/hearing/watching/page/sample.watching.json";
import { clipShown, heading, menu, recordingAt } from "../src/voicewell/bench/hearing/watching/page/shown";
import type { Watched, WatchedClip, WatchedPhone } from "../src/voicewell/bench/hearing/watching/page/watching_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Watching file's definition.
const run = sample as unknown as Watched;
const clip = run.clips[0] as WatchedClip;
// Phone 1's Recording starts 2 s before the session; Phone 2 tapped 3 s into it.
const [phone1, phone2] = clip.phones as [WatchedPhone, WatchedPhone];

describe("The clocks", () => {
  test("a session's moment falls at its second of each Phone's Recording, negative before that Phone's tap", () => {
    expect(recordingAt(phone1, 1)).toBe(3);
    expect(recordingAt(phone2, 5)).toBe(2);
    expect(recordingAt(phone2, 1)).toBe(-2);
  });
});

// Each Bubble the Phone page's screen shows at the session's moment `at`, as clipShown shows it of the Phone
// numbered `phone`: its Temporary voice, its words in the Reading language, and the spoken words not yet translated.
function bubblesAt(phone: number, at: number) {
  const screen = clipShown(clip).screenAt(phone, at);
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly { readonly text: string }[]): string {
  return words.map((word) => word.text).join(" ");
}

describe("The Phone's screen", () => {
  test("shows each message its Phone received by the moment, and nothing received after", () => {
    expect(bubblesAt(0, 1.55)).toEqual([]);
    expect(bubblesAt(0, 2)).toEqual([[0, "안녕", "there"]]);
    expect(bubblesAt(0, 8.5)).toEqual([
      [1, "안녕하세요", ""],
      [1, "음", ""],
    ]);
    expect(bubblesAt(0, 9.5)).toEqual([[1, "음", ""]]);
  });
});

// The lane named `lane`, as the Phone named `phone` is watched.
function laneOf(lane: string, phone = "Phone 1") {
  const shown = clipShown(clip)
    .lanes(phone)
    .find((each) => each.lane === lane);
  if (shown === undefined) {
    throw new Error(`no lane ${lane}`);
  }
  return shown;
}

describe("The Sent to Phone lane", () => {
  test("shows every message each Phone received, of every kind, once, at the moment it arrived", () => {
    for (const phone of clip.phones) {
      const lane = laneOf("Sent to Phone", phone.name);
      const rows = [...lane.chips.map(({ moment }) => moment), ...lane.bars.flatMap(({ bar }) => bar.sends)];
      expect(rows.every((row) => row.phone === phone.name)).toBe(true);
      expect(rows.map((row) => row.at).sort((one, other) => one - other)).toEqual(phone.received.map(({ at }) => at));
    }
  });
});

describe("Which run and side", () => {
  test("the heading names the run, its side and the run a kept before side was first played in", () => {
    expect(heading(run)).toBe(
      "Run 2026-12-08-0930-sample, before side, kept from run 2026-12-07-1800-sample: " +
        "the plan 2026-12-08-0930-sample, played 2026-12-08 09:30",
    );
    expect(heading({ ...run, side: "after", kept_from: null })).toBe(
      "Run 2026-12-08-0930-sample, after side: the plan 2026-12-08-0930-sample, played 2026-12-08 09:30",
    );
  });
});

describe("The drop-down of Test clips", () => {
  test("offers each Test clip the side played under its situation, and nothing before the side arrives", () => {
    expect(menu(run).map(({ label, choices }) => [label, choices.map(({ value, text }) => [value, text])])).toEqual([
      ["two-people", [["two-people-1", "two-people-1"]]],
    ]);
    expect(menu(null)).toEqual([]);
  });
});
