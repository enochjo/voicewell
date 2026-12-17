// The Viewer, from its data half: what it shows of a run and of a played Clip at a moment, read from a sample of what
// the Viewer sends the page, which scripts/check reads through the Viewer file's one definition, so the Benchmark could have
// sent it.
import { describe, expect, test } from "vitest";
import sample from "../src/voicewell/benchmark/viewer/page/sample.viewer.json";
import {
  clipShown,
  errorsShown,
  scoresShown,
  wholeRun,
  worstEstimated,
} from "../src/voicewell/benchmark/viewer/page/shown";
import type { ViewerClip, ViewerDiarizationRun } from "../src/voicewell/benchmark/viewer/page/viewer_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Viewer file's definition.
const run = sample as unknown as ViewerDiarizationRun;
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

describe("The reader's Phone", () => {
  test("shows the Bubbles in Korean the reader Phone received by the moment", () => {
    const screen = clipShown(clip).readerAt(8.5);
    const bubbles = screen.kind === "in_session" ? screen.bubbles : [];
    expect(bubbles.map((bubble) => [bubble.voice, text(bubble.translated)])).toEqual([
      [1, "안녕하세요"],
      [1, "음"],
    ]);
  });
});

describe("The worst-estimated Clauses", () => {
  test("list each Condition's Clauses worst first, each opening in its Clip when its translation reached the reader", () => {
    expect(
      worstEstimated(run).map(({ condition, clauses }) => [
        condition,
        clauses.map(({ place, at, where, text, estimate }) => [place, at, where, text, estimate]),
      ]),
    ).toEqual([
      [
        "two-people",
        [
          ["two-people-1", 8, "two-people-1 · 0:08", "hi → 음", "12"],
          ["two-people-1", 4.95, "two-people-1 · 0:04", "hello there → 안녕하세요", "1.5"],
        ],
      ],
    ]);
  });
});

describe("The timeline", () => {
  // On the Reference's clock, Phone 1's Recording, 2 s ahead of the session's: A says "hello there" 3 s to 4 s, "hello"
  // shown under voice 2 and "there" deleted; B says "hi" 7 s to 7.5 s, deleted.
  const timeline = clipShown(clip).timeline("Phone 1");

  test("its Said row is the Reference, each word marked a deletion, a substitution or a speaker confusion", () => {
    expect(
      timeline.said.blocks.map(({ speaker, from, to, words }) => [
        speaker,
        from,
        to,
        words.map(({ text, fate, told }) => [text, fate, told]),
      ]),
    ).toEqual([
      [
        "A",
        3,
        4,
        [
          ["hello", "speaker confusion", "shown as voice 2's"],
          ["there", "deletion", "deleted"],
        ],
      ],
      ["B", 7, 7.5, [["hi", "deletion", "deleted"]]],
    ]);
  });
});

describe("The scores", () => {
  test("show every Metric of the clip with all its figures, a column per row, marking each figure past its limit", () => {
    const scores = scoresShown(clip);
    expect(scores.rows).toEqual(["Short reply", "Plain turns"]);
    expect(scores.every.map(({ metric, limit }) => [metric, limit])).toEqual([
      ["Word error rate", null],
      ["Latency", "1 s or less, median and slowest"],
      ["deletions", null],
    ]);
    expect(
      scores.every.map((score) => [
        score.metric,
        score.byRow.map(({ figures }) =>
          figures.map((each) => `${each.name} ${each.value}${each.beyond ? " beyond" : ""}`),
        ),
      ]),
    ).toEqual([
      ["Word error rate", [["share 0.25"], ["share 0.5"]]],
      [
        "Latency",
        [
          ["median 0.8 s", "slowest 1.2 s beyond"],
          ["median 1.4 s beyond", "slowest 2.1 s beyond"],
        ],
      ],
      ["deletions", [["share 0"], ["share 0.1"]]],
    ]);
  });
});

// The sample's Errors hold every status: new, still there and fixed.
const EVERY_STATUS = new Set(["new", "still there", "fixed"] as const);

describe("The Errors", () => {
  test("each Error says its clip and moment, and what was really said beside what the phone showed", () => {
    const rows = errorsShown(run, EVERY_STATUS).groups.flatMap(({ errors }) => errors);

    expect(rows.map(({ at, where, text }) => [at, where, text])).toEqual([
      [5, "two-people-1 · 0:05", "B: hi → nothing"],
      [1.5, "two-people-1 · 0:01", "A: there → nothing"],
      [1, "two-people-1 · 0:01", "A: hello → voice 2: hello"],
      // An Error of translation opens when its translation reached the reader.
      [8, "two-people-1 · 0:08", "hi → 음"],
      [5, "two-people-1 · 0:05", "B: hi → voice 2: high"],
    ]);
  });
});

describe("The whole run, earlier run → this run", () => {
  test("its heading counts the figures that got better, worse and stayed about the same", () => {
    expect(wholeRun(run).heading).toBe("0 better · 1 worse · 3 about the same");
  });
});
