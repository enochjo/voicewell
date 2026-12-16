// The Viewer, from its data half: what it shows of a run and of a played Clip at a moment, read from a sample of what
// the Viewer sends the page, which scripts/check reads through the Viewer file's one definition, so the Benchmark could have
// sent it.
import { describe, expect, test } from "vitest";
import languagesSample from "../src/voicewell/benchmark/viewer/page/sample.languages.viewer.json";
import sample from "../src/voicewell/benchmark/viewer/page/sample.viewer.json";
import {
  clipShown,
  errorsShown,
  scoresShown,
  stretchShown,
  wholeRun,
} from "../src/voicewell/benchmark/viewer/page/shown";
import type {
  ViewerClip,
  ViewerDiarizationRun,
  ViewerStretch,
  ViewerTranslationRun,
} from "../src/voicewell/benchmark/viewer/page/viewer_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Viewer file's definition.
const run = sample as unknown as ViewerDiarizationRun;
const clip = run.after.clips[0] as ViewerClip;

// Each Bubble the Phone page's screen shows at the session's moment `at`, as clipShown shows it of the Phone
// numbered `phone`: its Voice, its words in the Reading language, and the spoken words not yet translated.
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
      [5, "two-people-1 · 0:05", "B: hi → voice 2: high"],
    ]);
  });
});

// The three-language sample: Korean, English and Spanish, each said in a meeting of its own and read in the other two.
// Read in Spanish, the stretch from KOR01's 1:00 got slow; EN2002a's "the meeting" was left untranslated and strayed.
const three = languagesSample as unknown as ViewerTranslationRun;
const korean = three.after.stretches[0] as ViewerStretch;
const english = three.after.stretches[1] as ViewerStretch;

describe("The language grid, on a run of three languages", () => {
  test("fills each Clause's row across the columns: the words where said, each reader's reading in its own", () => {
    const rows = (viewed: ViewerStretch) =>
      stretchShown(viewed, three)
        .rowsAt(20)
        .rows.map(({ column, words, cells }) => [column, words, cells.map((cell) => cell?.text ?? null)]);
    expect(rows(korean)).toEqual([
      [
        0,
        "이번 분기 예산부터 보죠",
        [null, "Let's start with this quarter's budget", "Empecemos con el presupuesto de este trimestre"],
      ],
      [0, "네 좋습니다", [null, "Yes, sounds good", "Sí, de acuerdo"]],
    ]);
    expect(rows(english)[0]).toEqual([1, "the meeting", ["회의", null, "la meeting"]]);
  });
});

describe("The whole run, before → after", () => {
  test("its heading counts the figures that got better, worse and stayed about the same", () => {
    expect(wholeRun(run).heading).toBe("0 better · 1 worse · 3 about the same");
  });
});
