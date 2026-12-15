// Watching, from its data half: what it shows of a run and of a played Test clip at a moment, read from a sample of what
// Watching sends the page, which scripts/check reads through the Watching file's one definition, so the Bench could have
// sent it.
import { describe, expect, test } from "vitest";
import languagesSample from "../src/voicewell/bench/watching/page/sample.languages.watching.json";
import sample from "../src/voicewell/bench/watching/page/sample.watching.json";
import { clipShown, flagsShown, scoresShown, stretchShown, wholeRun } from "../src/voicewell/bench/watching/page/shown";
import type {
  WatchedClip,
  WatchedHearingRun,
  WatchedStretch,
  WatchedTranslationRun,
} from "../src/voicewell/bench/watching/page/watching_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Watching file's definition.
const run = sample as unknown as WatchedHearingRun;
const clip = run.after.clips[0] as WatchedClip;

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

describe("The Hearing timeline", () => {
  // On the Answer key's clock, Phone 1's Recording, 2 s ahead of the session's: A says "hello there" 3 s to 4 s, "hello"
  // shown under voice 2 and "there" missed; B says "hi" 7 s to 7.5 s, missed.
  const timeline = clipShown(clip).timeline("Phone 1");

  test("its Said row is the Answer key, each word marked missed, misheard or given to the wrong person", () => {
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
          ["hello", "wrong person", "shown as voice 2's"],
          ["there", "missed", "missed"],
        ],
      ],
      ["B", 7, 7.5, [["hi", "missed", "missed"]]],
    ]);
  });
});

describe("The scores", () => {
  test("show every Measure of the clip with all its figures, a column per row, marking each figure past its limit", () => {
    const scores = scoresShown(clip);
    expect(scores.rows).toEqual(["Short reply", "Plain turns"]);
    expect(scores.every.map(({ measure, limit }) => [measure, limit])).toEqual([
      ["tcpWER", null],
      ["First shown", "1 s or less, typical and slowest"],
      ["missed", null],
    ]);
    expect(
      scores.every.map((score) => [
        score.measure,
        score.byRow.map(({ figures }) =>
          figures.map((each) => `${each.name} ${each.value}${each.beyond ? " beyond" : ""}`),
        ),
      ]),
    ).toEqual([
      ["tcpWER", [["share 0.25"], ["share 0.5"]]],
      [
        "First shown",
        [
          ["typical 0.8 s", "slowest 1.2 s beyond"],
          ["typical 1.4 s beyond", "slowest 2.1 s beyond"],
        ],
      ],
      ["missed", [["share 0"], ["share 0.1"]]],
    ]);
  });
});

// The sample's Flags hold every status: new, still there and fixed.
const EVERY_STATUS = new Set(["new", "still there", "fixed"] as const);

describe("The Flags", () => {
  test("each Flag says its clip and moment, and what was really said beside what the phone showed", () => {
    const rows = flagsShown(run, EVERY_STATUS).groups.flatMap(({ flags }) => flags);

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
const three = languagesSample as unknown as WatchedTranslationRun;
const korean = three.after.stretches[0] as WatchedStretch;
const english = three.after.stretches[1] as WatchedStretch;

describe("The language grid, on a run of three languages", () => {
  test("fills each Clause's row across the columns: the words where said, each reader's reading in its own", () => {
    const rows = (watched: WatchedStretch) =>
      stretchShown(watched, three)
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
