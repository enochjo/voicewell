// The Viewer, from its data half: what it shows of a played Clip at a moment, read from a sample of what
// the Viewer sends the page, which scripts/check reads through the Viewer file's one definition, so the Benchmark could have
// sent it.
import { describe, expect, test } from "vitest";
import sample from "../src/voicewell/benchmark/viewer/page/sample.viewer.json";
import { clipShown } from "../src/voicewell/benchmark/viewer/page/shown";
import type { ViewerClip, ViewerRun } from "../src/voicewell/benchmark/viewer/page/viewer_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Viewer file's definition.
const run = sample as unknown as ViewerRun;
const clip = run.this_run.clips[0] as ViewerClip;

// Each Bubble the Phone page's screen shows at the session's moment `at`, as clipShown shows it of the Phone
// numbered `phone`: its Voice, its words in the Target language, and its Partial words, not yet translated.
function bubblesAt(phone: number, at: number) {
  const screen = clipShown(clip).screenAt(phone, at);
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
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

describe("The Diarization timeline", () => {
  test("marks each drift flag the Trace kept of the Phone viewed at its instant, with the Voice it sounded like", () => {
    const shown = clipShown(clip);
    const flags = (phone: string) => shown.timeline(phone).driftFlags.map(({ at, soundsLike }) => [at, soundsLike]);

    expect(flags("Phone 1")).toEqual([[shown.toReference(7.6), "V2"]]);
    expect(flags("Phone 2")).toEqual([[shown.toReference(9.1), "no known voice"]]);
  });

  test("shows each final spot of every Phone in the Words row, with its candidates' chances and the one shown marked", () => {
    const shown = clipShown(clip);
    const spots = shown
      .timeline("Phone 1")
      .words.blocks.map(({ from, to, candidates }) => [
        from,
        to,
        candidates.map(({ word, chance, isShown }) => [word, chance, isShown]),
      ]);

    expect(spots).toEqual([
      [
        shown.toReference(1.0),
        shown.toReference(1.4),
        [
          ["hello", 0.9, true],
          [null, 0.1, false],
        ],
      ],
      [
        shown.toReference(1.5),
        shown.toReference(1.7),
        [
          [null, 0.6, true],
          ["uh", 0.4, false],
        ],
      ],
    ]);
  });
});
