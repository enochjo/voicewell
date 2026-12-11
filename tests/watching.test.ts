// Watching, from its data half: what it shows of a saved Test clip at a moment, read from a sample Watching file that
// scripts/check reads through the Watching file's one definition, so it is one the Bench could have written.
import { describe, expect, test } from "vitest";
import sample from "../src/voicewell/bench/watching/page/sample.watching.json";
import {
  answerKeyAt,
  barAt,
  type LiveBar,
  menu,
  recordingAt,
  sessionAt,
  watchedClip,
} from "../src/voicewell/bench/watching/page/shown";
import type {
  Received,
  WatchedClip,
  WatchedPhone,
  WatchingFile,
} from "../src/voicewell/bench/watching/page/watching_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Watching file's definition.
const run = sample as unknown as WatchingFile;
const clip = run.clips[0] as WatchedClip;
// Phone 1's Recording starts 2 s before the session; Phone 2 tapped 3 s into it.
const [phone1, phone2] = clip.phones as [WatchedPhone, WatchedPhone];

describe("The clocks", () => {
  test("a session's moment falls at its second of each Phone's Recording, negative before that Phone's tap", () => {
    expect(recordingAt(phone1, 1)).toBe(3);
    expect(recordingAt(phone2, 5)).toBe(2);
    expect(recordingAt(phone2, 1)).toBe(-2);
  });

  test("a Recording's second falls at its moment on the session's clock", () => {
    expect(sessionAt(phone1, 3)).toBe(1);
    expect(sessionAt(phone2, 0)).toBe(3);
  });
});

// Each Bubble the Phone page's screen shows at the session's moment `at`, as watchedClip shows it of the Phone
// numbered `phone`: its Temporary voice, its words in the Reading language, and the spoken words not yet translated.
function bubblesAt(phone: number, at: number) {
  const screen = watchedClip(clip).screenAt(phone, at);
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

  test("is each Phone's own", () => {
    expect(bubblesAt(1, 5.6)).toEqual([[0, "안녕", ""]]);
    expect(bubblesAt(0, 5.6)).toEqual([[1, "안녕하세요", ""]]);
  });

  test("highlights a corrected Bubble for about 2 seconds, as the Phone page's timer would, then not", () => {
    const highlighted = (at: number) => {
      const screen = watchedClip(clip).screenAt(0, at);
      return screen.kind === "in_session" ? [...screen.highlightedBubbles.keys()] : [];
    };
    expect(highlighted(5.5)).toEqual([0]);
    expect(highlighted(7.5)).toEqual([]);
  });
});

describe("The Answer key", () => {
  // Its lines are timed on Phone 1's Recording, which is 2 s ahead of the session's clock.
  test("marks the line last begun by the moment, lit while it is still being said", () => {
    const at = (session: number) => {
      const key = answerKeyAt(clip, session);
      return { current: key.current, lit: key.lines.map((line) => line.lit), begun: key.lines.map((l) => l.begun) };
    };
    expect(at(0.5)).toEqual({ current: -1, lit: [false, false], begun: [false, false] });
    expect(at(1.5)).toEqual({ current: 0, lit: [true, false], begun: [true, false] });
    expect(at(3)).toEqual({ current: 0, lit: [false, false], begun: [true, false] });
    expect(at(5.2)).toEqual({ current: 1, lit: [false, true], begun: [true, true] });
  });

  test("gives each line its True speaker and its words", () => {
    expect(answerKeyAt(clip, 0).lines.map(({ speaker, said }) => [speaker, said])).toEqual([
      ["A", "hello there"],
      ["B", "hi"],
    ]);
  });
});

// The lane named `lane`, as the Phone named `phone` is watched.
function laneOf(lane: string, phone = "Phone 1") {
  const shown = watchedClip(clip)
    .lanes(phone)
    .find((each) => each.lane === lane);
  if (shown === undefined) {
    throw new Error(`no lane ${lane}`);
  }
  return shown;
}

describe("The lanes", () => {
  test("are drawn top to bottom in the order the work flows", () => {
    expect(
      watchedClip(clip)
        .lanes("Phone 1")
        .map((each) => each.lane),
    ).toEqual(["Hearing", "Who said it", "Lines", "Cleanup", "Translation", "Sent to Phone"]);
  });

  test("pack each chip into the first row free by its moment, at most three rows, sharing the last when full", () => {
    const lane = laneOf("Who said it");
    expect(lane.chips.map(({ moment, row }) => [moment.at, row])).toEqual([
      [2, 0],
      [2.1, 1],
      [2.2, 2],
      [2.3, 2],
      [20, 0],
    ]);
    expect(lane.chips.map(({ next }) => next)).toEqual([20, undefined, 2.3, undefined, undefined]);
    expect(lane.chipRows).toBe(3);
  });

  test("draw the watched Phone's words heard as a bar per Live line, and another Phone's on its thin grey line", () => {
    const hearing = laneOf("Hearing");
    expect(hearing.chips).toEqual([]);
    expect(hearing.bars.map(({ bar, row }) => [bar.phone, bar.start, bar.end, row])).toEqual([
      ["Phone 1", 1.2, 2.1, 0],
    ]);
    expect(hearing.barRows).toBe(1);
    expect(hearing.others.map((other) => [other.phone, other.start, other.end])).toEqual([["Phone 2", 4.8, 5.3]]);
    expect(hearing.greyLines).toEqual(["Phone 2"]);
  });

  test("draw another Phone's moment as a mark of no length, and give no grey line to a lane only the watched Phone has", () => {
    expect(laneOf("Translation").others.map((other) => [other.phone, other.start, other.end])).toEqual([
      ["Phone 2", 7.5, 7.5],
    ]);
    expect(laneOf("Lines").greyLines).toEqual([]);
  });

  test("show a bar's words as sent by the moment, its share done, and the moment a click explains", () => {
    const { bar } = laneOf("Hearing").bars[0] as { readonly bar: LiveBar };
    expect(barAt("Hearing", bar, 1.4)).toMatchObject({ label: 'Phone 1 heard: "hello"', shownNow: { at: 1.2 } });
    expect(barAt("Hearing", bar, 3).done).toBe(100);
  });

  test("stay at the last moment kept once the Recording has ended", () => {
    expect(watchedClip(clip).lanesAt(4)).toBe(4);
    expect(watchedClip(clip).lanesAt(Number.POSITIVE_INFINITY)).toBe(20);
  });
});

// Every kind of message the Phone link sends a Phone: a kind it gains fails the type check here until it is listed,
// and scripts/check until the sample holds one, and then the tests below until the lane shows it.
const EVERY_KIND: Readonly<Record<Received["message"]["kind"], null>> = {
  hosts_phone: null,
  guests_phone: null,
  line_saved: null,
  live_line: null,
  live_line_ended: null,
  voice_changed: null,
  voice_named: null,
  corrected: null,
  bubble: null,
  bubble_ended: null,
};

describe("The Sent to Phone lane", () => {
  test("the sample holds a message of every kind a Phone is sent", () => {
    const kinds = new Set(clip.phones.flatMap((phone) => phone.received.map(({ message }) => message.kind)));
    expect([...kinds].sort()).toEqual(Object.keys(EVERY_KIND).sort());
  });

  test("shows every message each Phone received, of every kind, once, at the moment it arrived", () => {
    for (const phone of clip.phones) {
      const lane = laneOf("Sent to Phone", phone.name);
      const rows = [...lane.chips.map(({ moment }) => moment), ...lane.bars.flatMap(({ bar }) => bar.sends)];
      expect(rows.every((row) => row.phone === phone.name)).toBe(true);
      expect(rows.map((row) => row.at).sort((one, other) => one - other)).toEqual(phone.received.map(({ at }) => at));
    }
  });

  test("draws a Live line as one bar from its first send to its end, its words as they grew", () => {
    const bars = laneOf("Sent to Phone").bars.map(({ bar }) => [
      bar.start,
      bar.end,
      bar.sends.map((send) => send.label),
      bar.ended?.at,
    ]);
    expect(bars).toEqual([
      [1, 1.5, ["no words yet", '"hello there"'], undefined],
      [3, 3.6, ['"um"', "words taken back", "ended"], 3.6],
    ]);
  });
});

describe("The drop-down of Test clips", () => {
  test("offers each run's Test clips under their Scenario and language, named with the run's branch and date", () => {
    const { groups, notKept } = menu({ english: null, korean: run });
    expect(groups.map(({ label, choices }) => [label, choices.map(({ value, text }) => [value, text])])).toEqual([
      ["Two people talk, Korean", [["korean two-people-1", "two-people-1 (Korean, sample, 2026-12-08 09:30)"]]],
    ]);
    expect(notKept).toEqual(["No scripts/bench run has kept a Watching file yet."]);
  });

  test("says nothing of missing runs before they arrive", () => {
    expect(menu(null)).toEqual({ groups: [], notKept: [] });
  });
});

describe("Stepping through moments", () => {
  test("lands on the watched Phone's next or previous moment, a bar being one step, skipping other Phones'", () => {
    const shown = watchedClip(clip);
    const forward: number[] = [];
    for (let landed = shown.step("Phone 1", null, 0, 1); landed !== undefined; ) {
      forward.push(landed.at);
      landed = shown.step("Phone 1", landed, landed.at, 1);
    }
    expect(forward).toEqual([0.1, 1, 1.2, 1.6, 2, 2.1, 2.2, 2.3, 2.4, 2.5, 3, 4, 4.5, 4.9, 4.9, 4.95, 5, 8, 9, 20]);
    expect(shown.step("Phone 1", null, 2.05, -1)?.at).toBe(2);
  });
});
