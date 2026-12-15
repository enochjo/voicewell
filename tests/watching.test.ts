// Watching, from its data half: what it shows of a run and of a played Test clip at a moment, read from a sample of what
// Watching sends the page, which scripts/check reads through the Watching file's one definition, so the Bench could have
// sent it.
import { describe, expect, test } from "vitest";
import languagesSample from "../src/voicewell/bench/watching/page/sample.languages.watching.json";
import translationSample from "../src/voicewell/bench/watching/page/sample.translation.watching.json";
import sample from "../src/voicewell/bench/watching/page/sample.watching.json";
import {
  beforeAndAfter,
  clauseTrack,
  clipShown,
  clock,
  FIRST_ZOOM,
  firstView,
  flagsShown,
  glideAt,
  heading,
  heardAt,
  hop,
  languageGrid,
  menu,
  pairGoesTo,
  playFrom,
  type ReadingCell,
  recordingAt,
  runLanguages,
  type ShownFlag,
  scoresShown,
  scrubbed,
  sessionBar,
  silentAt,
  stretchMenu,
  stretchShown,
  TOOK_TO_APPEAR_GUIDES,
  ticks,
  timelineFrame,
  watchingColumns,
  whoIsWho,
  wholeRun,
  ZOOMS,
} from "../src/voicewell/bench/watching/page/shown";
import type {
  Flag,
  Moment,
  ShownLine,
  WatchedClip,
  WatchedHearingRun,
  WatchedPair,
  WatchedPhone,
  WatchedStretch,
  WatchedTranslationRun,
} from "../src/voicewell/bench/watching/page/watching_file";

// JSON is read with plain strings for its kinds; scripts/check holds the sample to the Watching file's definition.
const run = sample as unknown as WatchedHearingRun;
const clip = run.after.clips[0] as WatchedClip;
// Phone 1's Recording starts 2 s before the session; Phone 2 tapped 3 s into it.
const [phone1, phone2] = clip.phones as [WatchedPhone, WatchedPhone];

describe("The clocks", () => {
  test("a session's moment falls at its second of each Phone's Recording, negative before that Phone's tap", () => {
    expect(recordingAt(phone1, 1)).toBe(3);
    expect(recordingAt(phone2, 5)).toBe(2);
    expect(recordingAt(phone2, 1)).toBe(-2);
  });

  test("the session ends at the last moment any Phone received a message or the Intestines kept, whichever Phone is watched", () => {
    expect(clipShown(clip).end).toBe(20);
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

  test("its On the phone row places each line when it appeared, says it late when slow, and marks a voice given to someone else's words", () => {
    // Voice 2 is A's, so a line of it while B speaks is B's words under A's voice.
    const given = { ...clip, lines: [...clip.lines, { ...(clip.lines[0] as ShownLine), start_s: 7, end_s: 7.5 }] };
    expect(
      clipShown(given)
        .timeline("Phone 1")
        .shown.blocks.map(({ voice, speaker, words, from, to, late, givenToOther }) => [
          voice,
          speaker,
          words,
          from,
          to,
          late,
          givenToOther,
        ]),
    ).toEqual([
      ["V2", "A", "hello", 4, 4.5, null, false],
      ["V1", undefined, "um", 8.6, 9, "1.4 s late", false],
      ["V2", "A", "hello", 8, 8.5, null, true],
    ]);
  });

  test("a row takes as many layers as its blocks overlap, each block the first layer free when it starts", () => {
    const overlapping = {
      ...clip,
      lines: [...clip.lines, { ...(clip.lines[0] as ShownLine), start_s: 3.2, end_s: 3.4 }],
    };
    const row = clipShown(overlapping).timeline("Phone 1").shown;
    expect(row.blocks.map(({ from, layer }) => [from, layer])).toEqual([
      [4, 0],
      [8.6, 0],
      [4.2, 1],
    ]);
    expect(row.layers).toBe(2);
    expect(timeline.said.layers).toBe(1);
  });

  test("its Heard row is each Live line the watched Phone heard, from its first words to its last, saying its last", () => {
    expect(timeline.heard.blocks.map(({ key, from, to, words }) => [key, from, to, words])).toEqual([
      ["heard 1", 3.2, 3.6, "hello there"],
    ]);
    expect(
      clipShown(clip)
        .timeline("Phone 2")
        .heard.blocks.map(({ from, words }) => [from, words]),
    ).toEqual([[6.8, "hi"]]);
  });

  test("its Who said it row spans each turn credited to a voice, unsettled for a voice no one is yet, marked when given to someone else's voice", () => {
    // A credit as Who said it says it: its turn and voice as data; its label and explanation, for people, worded
    // as `say` words them.
    const credit =
      (say: (voice: string | null, start: number, end: number) => { label: string; explanation: string }) =>
      (at: number, voice: string | null, start: number, end: number, phone = "Phone 1"): Moment => ({
        at,
        lane: "Who said it",
        phone,
        ...say(voice, start, end),
        live_line: null,
        credited: { start, end, voice },
        bubble_language: null,
      });
    const creditsShown = (
      say: (voice: string | null, start: number, end: number) => { label: string; explanation: string },
    ) => {
      const said = credit(say);
      const credited = {
        ...clip,
        intestines: [
          ...clip.intestines,
          said(2.5, "Voice 2", 1, 2),
          said(6, null, 5, 5.5),
          said(6.1, "Temporary voice 3", 5, 5.5),
          said(6.2, "Voice 2", 5, 5.5),
          said(6.3, "Voice 2", 5, 5.5, "Phone 2"),
        ],
      };
      return clipShown(credited)
        .timeline("Phone 1")
        .credits.blocks.map(({ voice, speaker, from, to, goTo, unsettled, givenToOther }) => [
          voice,
          speaker,
          from,
          to,
          goTo,
          unsettled,
          givenToOther,
        ]);
    };
    const asToday = (voice: string | null, start: number, end: number) => ({
      label: `credited to ${voice ?? "a new voice"}`,
      explanation: `The turn from ${start.toFixed(1)} s to ${end.toFixed(1)} s was credited to ${voice ?? "a new voice"}: 0.91 likely the same person.`,
    });
    const reworded = () => ({ label: "who it was", explanation: "Somebody, sometime, for some reason." });
    const expected = [
      ["V2", "A", 3, 4, 4.5, false, false],
      ["new voice", undefined, 7, 7.5, 8, true, false],
      ["T3", undefined, 7, 7.5, 8.1, true, false],
      ["V2", "A", 7, 7.5, 8.2, false, true],
    ];
    expect(creditsShown(asToday)).toEqual(expected);
    expect(creditsShown(reworded)).toEqual(expected);
  });
});

describe("Moving through the Hearing timeline", () => {
  // Its row labels take 112 px at its left; the rest, 680 px here, shows time about the red line in its middle.
  test("the red line stays in the middle, time drawn about it at the zoom's px a second, about 20 s across at first", () => {
    const frame = timelineFrame(10, 792, ZOOMS[FIRST_ZOOM] as number);
    expect([frame.x(10), frame.x(12), frame.x(8)]).toEqual([452, 520, 384]);
    expect(frame.across).toBe(20);
    expect(frame.marks).toEqual([0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20]);
  });

  test("only what falls in sight is drawn, never behind the row labels", () => {
    const frame = timelineFrame(15, 792, 34);
    expect(frame.seen({ from: 14, to: 16 })).toBe(true);
    expect(frame.seen({ from: 0, to: 0.5 })).toBe(false);
    expect(frame.seen({ from: 31, to: 32 })).toBe(false);
  });

  test("dragging scrubs time, a drag right going back, never before the start", () => {
    expect(scrubbed(10, 68, 34)).toBe(8);
    expect(scrubbed(10, -34, 34)).toBe(11);
    expect(scrubbed(1, 340, 34)).toBe(0);
  });

  test("a click's jump glides there in a fifth of a second, fast at first and easing in", () => {
    const glide = { from: 2, to: 10, startedAt: 1000 };
    expect(glideAt(glide, 1000)).toEqual({ at: 2, done: false });
    expect(glideAt(glide, 1100)).toEqual({ at: 9, done: false });
    expect(glideAt(glide, 1200)).toEqual({ at: 10, done: true });
    expect(glideAt(glide, 1500)).toEqual({ at: 10, done: true });
  });
});

describe("The At panel", () => {
  // On the Answer key's clock, as the timeline: A says "hello there" 3 s to 4 s; "hello" appears 4 s to 4.5 s, 1 s
  // after it was said; B says "hi" 7 s to 7.5 s; "um" appears 8.6 s to 9 s, slow.
  const atPanel = (at: number, watched = clip) => clipShown(watched).at("Phone 1", at);

  test("says every turn being said at the playhead, each word marked, lit when its Said block is selected", () => {
    expect(
      atPanel(3.5).saying.map(({ speaker, words, litBy }) => [speaker, words.map(({ text }) => text), litBy]),
    ).toEqual([["A", ["hello", "there"], ["said 0"]]]);
    expect(atPanel(5).saying).toEqual([]);
  });

  test("says each line just shown on the phone, how long after it was said it appeared, and when its voice is someone else's", () => {
    expect(
      atPanel(4.2).showing.map(({ voice, words, wait, mismatch, litBy }) => [voice, words, wait, mismatch, litBy]),
    ).toEqual([["V2", "hello", { text: "appeared 1.0 s after it was said", slow: false }, null, ["line 0"]]]);
    expect(atPanel(9).showing.map(({ wait }) => wait)).toEqual([
      { text: "appeared 1.4 s after it was said, past First shown's limit", slow: true },
    ]);
    const given = { ...clip, lines: [{ ...(clip.lines[0] as ShownLine), start_s: 7, end_s: 7.5 }] };
    expect(atPanel(8.2, given).showing.map(({ mismatch }) => mismatch)).toEqual(["V2 is A, but B said it"]);
    // Shown while no one spoke: no one else's words, so nothing to say of its voice.
    const unsaid = { ...clip, lines: [{ ...(clip.lines[0] as ShownLine), start_s: 5, end_s: 5.5 }] };
    expect(atPanel(6.2, unsaid).showing.map(({ mismatch }) => mismatch)).toEqual([null]);
    expect(
      clipShown(unsaid)
        .timeline("Phone 1")
        .shown.blocks.map(({ givenToOther }) => givenToOther),
    ).toEqual([false]);
    expect(atPanel(6).showing).toEqual([]);
  });

  test("says everything inside within 2 s of the playhead, in time order, those still to come marked, each Live line's lit with its Heard block", () => {
    expect(
      atPanel(4.2).inside.map(({ at, lane, label, coming, goTo, litBy }) => [
        at,
        lane,
        label,
        coming,
        goTo,
        litBy.length,
      ]),
    ).toEqual([
      [3.2, "Hearing", "“hello”", false, 3.2, 2],
      [3.6, "Hearing", "“hello there”", false, 3.6, 2],
      [4, "Who said it", "turn found", false, 4, 1],
      [4.1, "Who said it", "Voice 2", false, 4.1, 1],
      [4.2, "Who said it", "joined", false, 4.2, 1],
      [4.3, "Who said it", "recognised", true, 4.3, 1],
      [4.4, "Lines", "line cut", true, 4.4, 1],
    ]);
    expect(atPanel(4.2).inside[0]?.litBy).toContain("heard 1");
    expect(atPanel(4.2).inside[0]?.explanation).toBe("Heard hello.");
  });
});

describe("The title bar", () => {
  test("names the run, both its sides, and the run a reused before side was first played in", () => {
    expect(heading(run)).toBe(
      "Run 2026-12-08-0930-sample, before and after · before kept from run 2026-12-07-1800-sample",
    );
    expect(heading({ ...run, kept_from: null })).toBe("Run 2026-12-08-0930-sample, before and after");
  });

  test("names the language a Hearing run heard", () => {
    expect(runLanguages(run)).toEqual({ text: "English", chips: [] });
  });

  test("offers each Test clip the run played to just watch, under its situation, and nothing before the run arrives", () => {
    expect(menu(run).map(({ label, choices }) => [label, choices.map(({ value, text }) => [value, text])])).toEqual([
      ["two-people", [["two-people-1", "two-people-1"]]],
    ]);
    expect(menu(null)).toEqual([]);
  });
});

describe("The columns", () => {
  const nothingDragged = { flags: null, phone: null, at: null };

  test("start with the left column and the phone 290 px, the At panel 360 px, and the route's own column taking the rest", () => {
    expect(watchingColumns(nothingDragged, 852, 200)).toEqual({ flags: 290, phone: 290, at: 360 });
  });

  test("a dragged column keeps within its bounds, the phone never taller than leaves room under it", () => {
    expect(watchingColumns({ flags: 100, phone: 100, at: 100 }, 852, 200)).toEqual({ flags: 180, phone: 180, at: 240 });
    expect(watchingColumns({ flags: 900, phone: 400, at: 900 }, 852, 200)).toEqual({ flags: 600, phone: 301, at: 800 });
    expect(watchingColumns(nothingDragged, 606, 200).phone).toBe(187);
  });

  test("with nothing under it, as on a Translation run, the phone starts as tall as the column, its 393 × 852 shape kept", () => {
    expect(watchingColumns(nothingDragged, 852, 0).phone).toBe(393);
    expect(watchingColumns(nothingDragged, 426, 0).phone).toBe(197);
    expect(watchingColumns({ ...nothingDragged, phone: 600 }, 852, 0).phone).toBe(393);
    expect(watchingColumns({ ...nothingDragged, phone: 250 }, 852, 0).phone).toBe(250);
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

describe("The time bar", () => {
  test("before a late Phone's tap the bar shows the striped stretch up to its tap and says when its audio starts", () => {
    expect(sessionBar(phone2, 1, 20)).toEqual({
      tapShare: 15,
      silence: "No audio before 0:03: Phone 2 hadn't started recording · starts in 2 s",
    });
    expect(sessionBar(phone2, 10, 20).silence).toBe("No audio before 0:03: Phone 2 hadn't started recording");
    expect(sessionBar(phone1, 10, 20)).toEqual({ tapShare: 0, silence: null });
  });

  test("the clock shows minutes and seconds, 0:00 before the session starts", () => {
    expect(clock(65.7)).toBe("1:05");
    expect(clock(3)).toBe("0:03");
    expect(clock(-2)).toBe("0:00");
  });
});

describe("Playing", () => {
  test("before a late Phone's tap time runs on in silence, and its Recording takes over from its tap", () => {
    const silent = playFrom(1, 20, 1000);
    expect(silentAt(silent, 2500)).toBe(2.5);
    expect(heardAt(phone2, silentAt(silent, 2500), true)).toBeNull();
    expect(silentAt(silent, 5000)).toBe(5);
    expect(heardAt(phone2, silentAt(silent, 5000), true)).toBe(2);
  });

  test("while a Phone's Recording loads time runs on in silence", () => {
    expect(heardAt(phone2, 5, false)).toBeNull();
  });

  test("play at the session's end starts again from its start", () => {
    expect(playFrom(20, 20, 0).from).toBe(0);
    expect(playFrom(19, 20, 0).from).toBe(19);
  });
});

// The sample's Flags, on Phone 1's Recording, which starts 2 s before the session: "hello" shown as another person's,
// new; "there" missed, still there; "hi" missed, new, where before it was misheard, now fixed.
const EVERY_STATUS = new Set(["new", "still there", "fixed"] as const);
const [wrongPerson, missedThere, missedHi, misheardHi] = run.flags as [Flag, Flag, Flag, Flag];

describe("The Flags", () => {
  test("the title bar counts the run's Flags new, still there and fixed", () => {
    expect(flagsShown(run, EVERY_STATUS).counts).toEqual({ new: 2, "still there": 1, fixed: 1 });
  });

  test("they group by kind, the worst kind first and alone open, most new then most in all, new first in each", () => {
    const { groups } = flagsShown(run, EVERY_STATUS);

    expect(groups.map(({ title, open, flags }) => [title, open, flags.map(({ flag }) => flag)])).toEqual([
      ["Missed words", true, [missedHi, missedThere]],
      ["Wrong person", false, [wrongPerson]],
      ["Misheard", false, [misheardHi]],
    ]);
    expect(groups.map(({ newCount }) => newCount)).toEqual([1, 1, 0]);
  });

  test("a count used as a filter lists only its Flags, the worst kind of them open, and leaves every count", () => {
    const fixed = flagsShown(run, new Set(["fixed"] as const));

    expect(fixed.groups.map(({ title, open, flags }) => [title, open, flags.map(({ flag }) => flag)])).toEqual([
      ["Misheard", true, [misheardHi]],
    ]);
    expect(fixed.counts).toEqual({ new: 2, "still there": 1, fixed: 1 });
  });

  test("each Flag says its clip and moment, and what was really said beside what the phone showed", () => {
    const rows = flagsShown(run, EVERY_STATUS).groups.flatMap(({ flags }) => flags);

    expect(rows.map(({ at, where, text }) => [at, where, text])).toEqual([
      [5, "two-people-1 · 0:05", "B: hi → nothing"],
      [1.5, "two-people-1 · 0:01", "A: there → nothing"],
      [1, "two-people-1 · 0:01", "A: hello → voice 2: hello"],
      [5, "two-people-1 · 0:05", "B: hi → voice 2: high"],
    ]);
  });

  test("an opened Flag says what each side showed in its place, before then after", () => {
    expect(beforeAndAfter(wrongPerson, run)).toEqual([
      ["Before the change", "voice 1: hello"],
      ["After the change", "voice 2: hello"],
    ]);
    expect(beforeAndAfter(missedThere, run)).toEqual([
      ["Before the change", "nothing"],
      ["After the change", "nothing"],
    ]);
    expect(beforeAndAfter(misheardHi, run)).toEqual([
      ["Before the change", "voice 2: high"],
      ["After the change", "voice 1: um"],
    ]);
  });

  test("the slider ticks each Flag of the clip watched at its moment, coloured by status, as the filter allows", () => {
    expect(ticks(run, "two-people-1", EVERY_STATUS, 20).map(({ share, flag }) => [share, flag.status])).toEqual([
      [5, "new"],
      [7.5, "still there"],
      [25, "new"],
      [25, "fixed"],
    ]);
    expect(ticks(run, "two-people-1", new Set(["new"] as const), 20).map(({ flag }) => flag)).toEqual([
      wrongPerson,
      missedHi,
    ]);
    expect(ticks(run, "another-clip", EVERY_STATUS, 20)).toEqual([]);
  });

  test("previous and next hop between the clip's Flags in order, from the one open, or else from the moment", () => {
    const ticked = ticks(run, "two-people-1", EVERY_STATUS, 20);
    const opened = flagsShown(run, EVERY_STATUS).groups[0]?.flags[1] as ShownFlag;
    expect(hop(ticked, opened, 0, 1)?.flag).toBe(missedHi);
    expect(hop(ticked, opened, 0, -1)?.flag).toBe(wrongPerson);
    expect(hop(ticked, ticked[0] as ShownFlag, 0, -1)).toBeUndefined();
    expect(hop(ticked, null, 3, 1)?.flag).toBe(missedHi);
    expect(hop(ticked, null, 3, -1)?.flag).toBe(missedThere);
  });

  test("previous and next skip the Flags the filter hides", () => {
    const newOnly = ticks(run, "two-people-1", new Set(["new"] as const), 20);
    const stillThere = flagsShown(run, EVERY_STATUS).groups[0]?.flags[1] as ShownFlag;
    expect(hop(newOnly, stillThere, 1.5, 1)?.flag).toBe(missedHi);
    expect(hop(newOnly, stillThere, 1.5, -1)?.flag).toBe(wrongPerson);
  });
});

describe("Who is who", () => {
  test("has a line per real speaker, most words shown first, each one voice, split, or never shown, and counts those not one voice", () => {
    expect(whoIsWho(clip)).toEqual({
      speakers: ["A", "B"],
      summary: "2 people · 1 not one voice",
      people: [
        { speaker: "A", voices: ["V2"], verdict: "✓", oneVoice: true },
        { speaker: "B", voices: [], verdict: "never shown", oneVoice: false },
      ],
    });
  });

  test("a speaker shown as several voices is split, in voice order, and one whose words showed only as others' voices says so", () => {
    const split: WatchedClip = {
      ...clip,
      who_is_who: [
        { speaker: "A", voices: ["voice 4", "voice 1", "voice 10"], words_shown: 12 },
        { speaker: "B", voices: [], words_shown: 2 },
        { speaker: "C", voices: ["voice 2"], words_shown: 5 },
      ],
    };

    expect(whoIsWho(split)).toEqual({
      speakers: ["A", "B", "C"],
      summary: "3 people · 2 not one voice",
      people: [
        { speaker: "A", voices: ["V1", "V4", "V10"], verdict: "split ×3", oneVoice: false },
        { speaker: "C", voices: ["V2"], verdict: "✓", oneVoice: true },
        { speaker: "B", voices: [], verdict: "only under others", oneVoice: false },
      ],
    });
    expect(whoIsWho({ ...split, who_is_who: [{ speaker: "A", voices: ["voice 1"], words_shown: 3 }] }).summary).toBe(
      "1 person · each one voice",
    );
  });
});

// A Translation run: three stretches of two Test meetings. The first, after the change, holds four Clauses in the order
// said: "Was exercise in", said by 1 s, explained rather than translated, showing 2.4 s later; "to", said by 2.5 s,
// showing 4 s later; "the meeting", said by 4 s, showing 12.5 s later; and "the meeting" again, said by 6 s, showing 3 s
// later.
const translationRun = translationSample as unknown as WatchedTranslationRun;
const stretch = translationRun.after.stretches[0] as WatchedStretch;

describe("The title row, on a Translation run", () => {
  test("offers each stretch the run played to just watch, under its Test meeting, by when in the meeting it ran", () => {
    expect(
      stretchMenu(translationRun).map(({ label, choices }) => [label, choices.map(({ value, text }) => [value, text])]),
    ).toEqual([
      [
        "EN2002a",
        [
          ["EN2002a 1530.25", "25:30 to 25:49"],
          ["EN2002a 1600", "26:40 to 26:50"],
        ],
      ],
      ["IS1009b", [["IS1009b 12", "0:12 to 0:20"]]],
    ]);
    expect(stretchMenu(null)).toEqual([]);
  });
});

describe("The Translation phone", () => {
  // Each Bubble the reader's screen shows at the stretch's moment `at`: its words in Korean, and whether it shows the
  // Speaking cue.
  const bubblesAt = (at: number) => {
    const screen = stretchShown(stretch, translationRun).screenAt(at);
    return screen.kind === "in_session"
      ? screen.bubbles.map((bubble) => [text(bubble.translated), bubble.speaking])
      : [];
  };

  test("shows exactly what the reader's Phone was sent by each moment: the Speaking cue, then the Korean", () => {
    expect(bubblesAt(0.5)).toEqual([]);
    expect(bubblesAt(1)).toEqual([["", true]]);
    expect(bubblesAt(3.4)).toEqual([
      ["Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요", false],
      ["", true],
    ]);
    expect(bubblesAt(17).map(([korean]) => korean)).toEqual([
      "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요",
      "to",
      "회의",
      "그 회의",
    ]);
  });

  test("plays to the stretch's end, or to the last message its reader was sent if later", () => {
    expect(stretchShown(stretch, translationRun).end).toBeCloseTo(19.06);
    expect(stretchShown(translationRun.after.stretches[1] as WatchedStretch, translationRun).end).toBe(10);
  });
});

describe("The language grid, on a one-pair run", () => {
  test("heads its columns by what each language did, as today: said, then on the phone", () => {
    expect(languageGrid(translationRun).map(({ code, heading }) => [code, heading])).toEqual([
      ["eng_Latn", "English said"],
      ["kor_Hang", "Korean on the phone"],
    ]);
  });

  test("names its pair in the title row, with no chips", () => {
    expect(runLanguages(translationRun)).toEqual({ text: "English → Korean", chips: [] });
  });

  test("puts each Clause's words in the column it was said in, its reading in the other", () => {
    const [first] = stretchShown(stretch, translationRun).rowsAt(20).rows;
    expect([first?.column, first?.words, first?.at, first?.cells.map((cell) => cell?.text ?? null)]).toEqual([
      0,
      "Was exercise in",
      "1.0 s",
      [null, "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요"],
    ]);
  });

  test("offers its one reader's phone, with no picker", () => {
    expect(stretchShown(stretch, translationRun).readers).toEqual(["Korean reader's phone"]);
  });

  test("gives its whole-run figures with no pair named over them", () => {
    expect(wholeRun(translationRun).groups.map(({ pair, row }) => [pair, row])).toEqual([[null, null]]);
  });
});

// The three-language sample: Korean, English and Spanish, each said in a meeting of its own and read in the other two.
// Read in Spanish, the stretch from KOR01's 1:00 got slow; EN2002a's "the meeting" was left untranslated and strayed.
const three = languagesSample as unknown as WatchedTranslationRun;
const korean = three.after.stretches[0] as WatchedStretch;
const english = three.after.stretches[1] as WatchedStretch;

describe("The language grid, on a run of three languages", () => {
  test("has a column per language, headed by its name alone, as each is said in some rows and read in others", () => {
    expect(languageGrid(three).map(({ code, heading }) => [code, heading])).toEqual([
      ["kor_Hang", "Korean"],
      ["eng_Latn", "English"],
      ["spa_Latn", "Spanish"],
    ]);
  });

  test("names each spoken language as a chip in the title row", () => {
    expect(runLanguages(three)).toEqual({ text: null, chips: ["Korean", "English", "Spanish"] });
  });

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

  test("judges each reading by its own pair's limit, a pair with none never strayed", () => {
    const drift = (watched: WatchedStretch, column: number) =>
      stretchShown(watched, three).rowsAt(20).rows[0]?.cells[column]?.drift.words;
    // English → Spanish strays past 5; Korean → Spanish has no limit yet, so a 6 is only a little off.
    expect(drift(english, 2)).toBe("strayed");
    expect(drift(korean, 2)).toBe("a little off");
  });

  test("offers a phone for each reader of the stretch, picked beneath it, each showing only what its reader was sent", () => {
    const shown = stretchShown(korean, three);
    expect(shown.readers).toEqual(["Korean read in English", "Korean read in Spanish"]);
    const bubbles = (reader: number) => {
      const screen = shown.screenAt(8, reader);
      return screen.kind === "in_session" ? screen.bubbles.map((bubble) => text(bubble.translated)) : [];
    };
    expect(bubbles(0)).toEqual(["Let's start with this quarter's budget", "Yes, sounds good"]);
    expect(bubbles(1)).toEqual(["Empecemos con el presupuesto de este trimestre", "Sí, de acuerdo"]);
  });

  test("groups its Flags by Language pair, each Flag with its kind, the pair with most new first", () => {
    const { groups } = flagsShown(three, EVERY_STATUS);
    expect(groups.map(({ title, open, flags }) => [title, open, flags.map(({ flag }) => flag.kind)])).toEqual([
      ["English read in Spanish", true, ["Left untranslated", "Meaning strayed"]],
      ["Korean read in Spanish", false, ["Slow to appear"]],
    ]);
  });

  test("an opened Flag says what its Reading language's reader saw, before then after", () => {
    const strayedInSpanish = three.flags[2] as Flag;
    expect(beforeAndAfter(strayedInSpanish, three)).toEqual([
      ["Spanish before", "la reunión"],
      ["Spanish after", "la meeting"],
    ]);
  });

  test("gives its whole-run figures pair by pair, in the plan's order", () => {
    const { heading, groups } = wholeRun(three);
    expect(heading).toBe("1 better · 2 worse · 27 about the same");
    expect(groups.map(({ pair, marks }) => [pair, marks.length])).toEqual([
      ["Korean read in English", 5],
      ["Korean read in Spanish", 5],
      ["English read in Korean", 5],
      ["English read in Spanish", 5],
      ["Spanish read in Korean", 5],
      ["Spanish read in English", 5],
    ]);
  });
});

describe("The Translation panel", () => {
  const rowsAt = (at: number) => stretchShown(stretch, translationRun).rowsAt(at);
  // A row's Korean cell: the second column's, as English was said in the first.
  const korean = (cells: readonly (ReadingCell | null)[]) => cells[1] as ReadingCell;

  test("has one row per Clause in the order said, each bar drawn from zero on a 10 s scale, the guides at 3 s and 5 s", () => {
    expect(TOOK_TO_APPEAR_GUIDES).toEqual([
      { seconds: 3, at: 30 },
      { seconds: 5, at: 50 },
    ]);
    expect(rowsAt(20).rows.map(({ words, cells }) => [words, korean(cells).bar.width])).toEqual([
      ["Was exercise in", 24],
      ["to", 40],
      ["the meeting", 100],
      ["the meeting", 30],
    ]);
  });

  test("colours a wait green to 3 s, amber to 5 s and red past, and fades only a bar over 10 s at its end", () => {
    expect(rowsAt(20).rows.map(({ cells }) => [korean(cells).bar.colour, korean(cells).bar.fades])).toEqual([
      ["green", false],
      ["amber", false],
      ["red", true],
      ["green", false],
    ]);
  });

  test("says each wait in seconds, marking one over 5 s", () => {
    expect(rowsAt(20).rows.map(({ cells }) => [korean(cells).wait.text, korean(cells).wait.slow])).toEqual([
      ["2.4 s", false],
      ["4.0 s", false],
      ["12.5 s", true],
      ["3.0 s", false],
    ]);
  });

  test("marks a Clause said but not yet on the phone as waiting, and gives its Korean once it is", () => {
    expect(rowsAt(5).rows.map(({ said, cells }) => [said, korean(cells).waiting])).toEqual([
      [true, false],
      [true, true],
      [true, true],
      [false, false],
    ]);
    expect(rowsAt(6.5).rows[1]?.cells[1]).toMatchObject({ text: "to", waiting: false });
  });

  test("draws the now line under the last Clause said by the moment, above every row before any is said", () => {
    expect(rowsAt(0).nowAfter).toBe(-1);
    expect(rowsAt(1).nowAfter).toBe(0);
    expect(rowsAt(5).nowAfter).toBe(2);
    expect(rowsAt(6).nowAfter).toBe(3);
  });

  test("reads each Meaning score in plain words, coloured, the score itself beside", () => {
    expect(
      rowsAt(20).rows.map(({ cells }) => [
        korean(cells).drift.words,
        korean(cells).drift.colour,
        korean(cells).drift.score,
      ]),
    ).toEqual([
      ["strayed", "red", "8.7"],
      ["kept", "green", "1.2"],
      ["a little off", "amber", "3.5"],
      ["kept", "green", "0.5"],
    ]);
  });

  test("reads a Meaning score as strayed only past its Language pair's limit, and never while it has none", () => {
    const pair = translationRun.pairs[0] as WatchedPair;
    const drifts = (limit: number | null) =>
      stretchShown(stretch, { ...translationRun, pairs: [{ ...pair, meaning_strayed_past: limit }] })
        .rowsAt(20)
        .rows.map(({ cells }) => korean(cells).drift.words);
    expect(drifts(9)).toEqual(["a little off", "kept", "a little off", "kept"]);
    expect(drifts(null)).toEqual(["a little off", "kept", "a little off", "kept"]);
  });
});

describe("Moving through the Clause panel", () => {
  // Rows 36 px tall, said at 1 s, 4 s, 4 s and 10 s of a 20 s stretch.
  const track = clauseTrack([1, 4, 4, 10], 20, 36);

  test("the now line sits under the last row said, gliding toward the next as its moment nears", () => {
    expect([0, 0.5, 1, 2.5, 4, 7, 10].map(track.y)).toEqual([0, 18, 36, 54, 108, 126, 144]);
  });

  test("past the last row the line runs on a row's height to the stretch's end, and no farther", () => {
    expect([15, 20, 99].map(track.y)).toEqual([162, 180, 180]);
  });

  test("a place among the rows, dragged or scrolled to, is the moment it falls at, held to the stretch", () => {
    expect([-5, 18, 54, 90, 126, 999].map(track.at)).toEqual([0, 0.5, 2.5, 4, 7, 20]);
  });

  test("a Clause said before the one above it moves the line no earlier than that one", () => {
    const outOfOrder = clauseTrack([3, 2], 10, 36);
    expect(outOfOrder.y(2.5)).toBe(30);
    expect(outOfOrder.y(3)).toBe(72);
  });

  test("each stretch says when each of its Clauses was said", () => {
    expect(stretchShown(stretch, translationRun).saidAt).toEqual(stretch.clauses.map(({ said_s }) => said_s));
  });
});

describe("The whole run, before → after", () => {
  test("its heading counts the figures that got better, worse and stayed about the same", () => {
    expect(wholeRun(run).heading).toBe("0 better · 1 worse · 3 about the same");
  });

  test("its figures are grouped by row, in the order the comparison gives them", () => {
    expect(
      wholeRun(run).groups.map((group) => [
        group.pair,
        group.row,
        group.marks.map((mark) => `${mark.name} ${mark.moved}`),
      ]),
    ).toEqual([
      [null, "short reply", ["tcpWER, share about the same", "First shown, typical worse"]],
      [null, "plain turns", ["tcpWER, share about the same", "First shown, typical about the same"]],
    ]);
  });
});

// The Translation sample's Flags: in the stretch from 25:30, "Was exercise in" explained, and its meaning strayed,
// new; "to" left untranslated and the first "the meeting" slow, still there; in the stretch from 26:40, "yes" slow, fixed.
const [explained, strayed, leftUntranslated, slowMeeting, slowYes] = translationRun.flags as [
  Flag,
  Flag,
  Flag,
  Flag,
  Flag,
];

describe("The Flags, on a Translation run", () => {
  test("each Flag says its Test meeting and when in it the Clause first showed, and its English beside its Korean", () => {
    const rows = flagsShown(translationRun, EVERY_STATUS).groups.flatMap(({ flags }) => flags);

    expect(rows.map(({ flag, at, where, text }) => [flag.kind, at, where, text])).toEqual([
      [
        "Haiku explained instead of translating",
        3.4,
        "EN2002a · 25:33",
        "Was exercise in → Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요",
      ],
      [
        "Meaning strayed",
        3.4,
        "EN2002a · 25:33",
        "Was exercise in → Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요",
      ],
      ["Left untranslated", 6.5, "EN2002a · 25:36", "to → to"],
      ["Slow to appear", 16.5, "EN2002a · 25:46", "the meeting → 회의"],
      ["Slow to appear", 7, "EN2002a · 26:47", "yes → 네"],
    ]);
  });

  test("they group by Language pair, a one-pair run's all under its pair, new first, then by time", () => {
    expect(
      flagsShown(translationRun, EVERY_STATUS).groups.map(({ title, open, newCount }) => [title, open, newCount]),
    ).toEqual([["English read in Korean", true, 2]]);
  });

  test("an opened Flag says the Korean each side showed for its English, before then after, flagged on either side or not", () => {
    expect(beforeAndAfter(explained, translationRun)).toEqual([
      ["Korean before", "운동하고 있었어"],
      ["Korean after", "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요"],
    ]);
    expect(beforeAndAfter(slowYes, translationRun)).toEqual([
      ["Korean before", "네"],
      ["Korean after", "네"],
    ]);
    expect(beforeAndAfter({ ...strayed, before: null }, translationRun)).toEqual([
      ["Korean before", "no Clause said like it"],
      ["Korean after", "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요"],
    ]);
  });

  test("the slider ticks each Flag of the stretch watched where its Clause first showed", () => {
    expect(ticks(translationRun, "EN2002a 1530.25", EVERY_STATUS, 20).map(({ share, flag }) => [share, flag])).toEqual([
      [17, explained],
      [17, strayed],
      [32.5, leftUntranslated],
      [82.5, slowMeeting],
    ]);
    expect(ticks(translationRun, "EN2002a 1600", EVERY_STATUS, 10).map(({ flag }) => flag)).toEqual([slowYes]);
  });
});

describe("The first view, on a one-pair run", () => {
  const view = firstView(translationRun);

  test("its verdict says nothing got worse, its one pair having only got better", () => {
    expect([view.verdict, view.worse]).toEqual(["Nothing got worse", false]);
  });

  test("its grid is one square, English said and read in Korean, better, with its 2 new Flags", () => {
    expect(view.grid.columns).toEqual(["Korean"]);
    expect(view.grid.rows.map(({ name, squares }) => [name, squares.map((square) => square?.sign ?? null)])).toEqual([
      ["English", ["▲2"]],
    ]);
  });

  test("its one card shows only the headline Measure that moved, its new Flags and how to watch it", () => {
    expect(view.cards).toEqual([
      {
        spoken: "eng_Latn",
        reading: "kor_Hang",
        name: "English read in Korean",
        moved: "better",
        newFlags: 2,
        lines: [{ name: "Lag, typical", before: "3.13 s", after: "3.08 s", moved: "better" }],
      },
    ]);
  });

  test("with nothing steady and every limit set, it has no steady line and no notes", () => {
    expect([view.steady, view.notes]).toEqual([null, []]);
  });

  test("every Measure of its pair is behind a fold", () => {
    expect(view.everyMeasure).toBe("Every Measure, every Language pair");
  });
});

describe("The first view, on a run of six Language pairs", () => {
  const view = firstView(three);

  test("its verdict counts the pairs that got worse out of every pair played", () => {
    expect([view.verdict, view.worse]).toEqual(["Worse in 1 of 6 Language pairs", true]);
  });

  test("its grid has the languages said in down the side and read in along the top, none read in itself", () => {
    expect(view.grid.columns).toEqual(["Korean", "English", "Spanish"]);
    expect(view.grid.rows.map(({ name, squares }) => [name, squares.map((square) => square?.sign ?? null)])).toEqual([
      ["Korean", [null, "▲", "?1"]],
      ["English", ["·", null, "▼2"]],
      ["Spanish", ["?", "?", null]],
    ]);
    expect(view.grid.rows[1]?.squares[2]?.square.moved).toBe("worse");
  });

  test("its cards are only the pairs that moved, worse first, each with only its headline Measures that moved", () => {
    expect(view.cards.map(({ name, moved, newFlags, lines }) => [name, moved, newFlags, lines])).toEqual([
      [
        "English read in Spanish",
        "worse",
        2,
        [{ name: "Meaning score, as finally shown", before: "0.85", after: "3.6", moved: "worse" }],
      ],
      [
        "Korean read in English",
        "better",
        0,
        [{ name: "Lag, typical", before: "2.3 s", after: "1.9 s", moved: "better" }],
      ],
    ]);
  });

  test("the pairs about the same fold into one line, those with no limit yet left to their note", () => {
    expect(view.steady).toEqual({ title: "About the same in 1", names: ["English read in Korean"] });
  });

  test("a note names the pairs with no Meaning-strayed limit yet", () => {
    expect(view.notes).toEqual([
      "No Meaning-strayed limit yet for Korean read in English, Korean read in Spanish, Spanish read in Korean, " +
        "Spanish read in English: their Meaning scores show, unflagged.",
    ]);
  });

  test("a square or card goes to its pair's first new Flag, or for a pair with no Flags to the first stretch it read", () => {
    const goes = (spoken: string, reading: string) => {
      const to = pairGoesTo(three, spoken, reading);
      return [to?.place, to?.flag?.flag.kind ?? null];
    };
    expect(goes("eng_Latn", "spa_Latn")).toEqual(["EN2002a 1530", "Left untranslated"]);
    expect(goes("kor_Hang", "spa_Latn")).toEqual(["KOR01 60", "Slow to appear"]);
    expect(goes("spa_Latn", "eng_Latn")).toEqual(["ES01 30", null]);
  });
});

describe("The first view, on a Hearing run", () => {
  const view = firstView(run);

  test("its verdict counts tables, and its grid is one square per table", () => {
    expect(view.verdict).toBe("Worse in 1 of 1 table");
    expect(view.grid.columns).toEqual([]);
    expect(view.grid.rows.map(({ name, squares }) => [name, squares.map((square) => square?.sign ?? null)])).toEqual([
      ["English", ["▼2"]],
    ]);
  });

  test("its card says each row's headline Measure that moved", () => {
    expect(view.cards.flatMap(({ lines }) => lines.map(({ name, moved }) => [name, moved]))).toEqual([
      ["short reply: First shown, typical", "worse"],
    ]);
    expect(view.everyMeasure).toBe("Every Measure, every table");
  });

  test("a square goes to its table's first new Flag, in its Test clip", () => {
    const goes = pairGoesTo(run, "eng_Latn", null);
    expect([goes?.place, goes?.flag?.flag.status]).toEqual(["two-people-1", "new"]);
  });
});
