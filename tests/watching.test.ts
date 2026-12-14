// Watching, from its data half: what it shows of a run and of a played Test clip at a moment, read from a sample of what
// Watching sends the page, which scripts/check reads through the Watching file's one definition, so the Bench could have
// sent it.
import { describe, expect, test } from "vitest";
import translationSample from "../src/voicewell/bench/watching/page/sample.translation.watching.json";
import sample from "../src/voicewell/bench/watching/page/sample.watching.json";
import {
  clipShown,
  clock,
  flagCard,
  flagsShown,
  happenedAround,
  heading,
  heardAt,
  hearingTimeline,
  hop,
  layout,
  menu,
  pickerPrompt,
  playFrom,
  recordingAt,
  routesPlayed,
  type ShownFlag,
  scoresShown,
  sessionBar,
  silentAt,
  stretchMenu,
  stretchShown,
  TOOK_TO_APPEAR_GUIDES,
  tickHovered,
  ticks,
  timelineView,
  whoIsWho,
  wholeRun,
} from "../src/voicewell/bench/watching/page/shown";
import type {
  Flag,
  WatchedClip,
  WatchedHearingRun,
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

describe("The Intestines lanes", () => {
  test("have no Cleanup lane: a Join shows in Who said it as a voices joined mark", () => {
    expect(
      clipShown(clip)
        .lanes("Phone 1")
        .map(({ lane }) => lane),
    ).toEqual(["Hearing", "Who said it", "Lines", "Translation", "Sent to Phone"]);
    expect(
      laneOf("Who said it")
        .chips.filter(({ joined }) => joined)
        .map(({ moment }) => [moment.at, moment.label]),
    ).toEqual([[4.9, "voices joined"]]);
  });
});

describe("What happened around the playhead", () => {
  test("is the three Intestines moments nearest it of the Phone watched or the whole session, in the order they happened", () => {
    const around = happenedAround(clip, "Phone 1", 6);
    expect(around.heading).toBe("What happened around 0:06");
    expect(around.moments.map(({ at, label }) => [at, label])).toEqual([
      [2.3, "recognised"],
      [2.4, "line cut"],
      [4.9, "voices joined"],
    ]);
    expect(happenedAround(clip, "Phone 2", 6).moments.map(({ at }) => at)).toEqual([2.3, 4.9, 7.5]);
  });
});

describe("The Hearing timeline", () => {
  // On the Answer key's clock, Phone 1's Recording: "hello there" said 3 s to 4 s, "hi" 7 s to 7.5 s.
  const timeline = hearingTimeline(clip);

  test("its Really said row is the Answer key, each turn's speaker and words when said", () => {
    expect(timeline.reallySaid).toEqual([
      { speaker: "A", words: "hello there", start: 3, end: 4 },
      { speaker: "B", words: "hi", start: 7, end: 7.5 },
    ]);
  });

  test("its Phone showed row is each line shown, under its voice, when heard", () => {
    expect(timeline.phoneShowed).toEqual([
      { voice: "Voice 2", words: "hello", start: 3, end: 3.5 },
      { voice: "Voice 1", words: "um", start: 7.2, end: 7.6 },
    ]);
  });

  test("its Delay row runs from each line said to its first showing, slow only past First shown's limit", () => {
    expect(timeline.delay).toEqual([
      { start: 3.5, end: 4.5, text: "+1.0 s", slow: false },
      { start: 7.6, end: 9, text: "+1.4 s", slow: true },
    ]);
  });

  test("its Went wrong row has a band for each word said wrong, where it was said", () => {
    expect(timeline.wentWrong).toEqual([
      { kind: "wrong person", start: 3, end: 3.5, text: '"hello" shown as voice 2\'s' },
      { kind: "missed", start: 3.5, end: 4, text: '"there" missed' },
      { kind: "missed", start: 7, end: 7.5, text: '"hi" missed' },
    ]);
  });

  test("its 0:00 playhead sits right of the row labels, never over them, even before the Recording starts", () => {
    expect(timelineView(0, 20, 532)).toEqual({ playhead: 132, scroll: 0, width: 132 + 20 * 34 + 200 });
    expect(timelineView(-2, 20, 532).playhead).toBe(132);
  });

  test("it scrolls to keep the playhead centred in the timeline right of the labels", () => {
    const { playhead, scroll } = timelineView(10, 20, 532);
    expect(playhead).toBe(472);
    expect(playhead - scroll).toBe((132 + 532) / 2);
    expect(timelineView(20, 20, 532).playhead - timelineView(20, 20, 532).scroll).toBe((132 + 532) / 2);
  });
});

describe("The title bar", () => {
  test("names the run, both its sides, and the run a reused before side was first played in", () => {
    expect(heading(run)).toBe(
      "Run 2026-12-08-0930-sample, before and after · before kept from run 2026-12-07-1800-sample",
    );
    expect(heading({ ...run, kept_from: null })).toBe("Run 2026-12-08-0930-sample, before and after");
  });

  test("offers each Test clip the run played to just watch, under its situation, and nothing before the run arrives", () => {
    expect(menu(run).map(({ label, choices }) => [label, choices.map(({ value, text }) => [value, text])])).toEqual([
      ["two-people", [["two-people-1", "two-people-1"]]],
    ]);
    expect(menu(null)).toEqual([]);
  });
});

describe("The columns", () => {
  test("the Flags column starts 310 px wide, the phone as wide as its 393 × 852 shape allows at full height, and the third takes the rest", () => {
    expect(layout(null, null, 852)).toEqual({
      columns: "310px 10px 393px 10px minmax(0, 1fr)",
      phone: { width: 393, height: 852 },
    });
  });

  test("a dragged phone keeps its 393 × 852 shape, never wider than full height allows nor narrower than 140 px", () => {
    expect(layout(null, 196.5, 852).phone).toEqual({ width: 196.5, height: 426 });
    expect(layout(null, 600, 852).phone).toEqual({ width: 393, height: 852 });
    expect(layout(null, 600, 426).phone).toEqual({ width: 196.5, height: 426 });
    expect(layout(null, 100, 852).phone.width).toBe(140);
  });

  test("a dragged Flags column keeps between 180 and 600 px", () => {
    expect(layout(250, null, 852).columns).toBe("250px 10px 393px 10px minmax(0, 1fr)");
    expect(layout(100, null, 852).columns).toBe("180px 10px 393px 10px minmax(0, 1fr)");
    expect(layout(900, null, 852).columns).toBe("600px 10px 393px 10px minmax(0, 1fr)");
  });
});

describe("The scores", () => {
  test("show the headline Measures by their first figure, marking it only where that figure is past its limit, and every figure in full", () => {
    const scores = scoresShown(clip);
    const wrong =
      "Wrong words: the share of words said that came out wrong, missed, misheard, extra or under the wrong person.";
    const first = "Typical wait from saying a word to its first appearing on the screen.";
    expect(scores.rows).toEqual([
      { name: "short reply", heading: "Short reply", counted: "1 wrong of 4 words said, 2 turns" },
      { name: "plain turns", heading: "Plain turns", counted: "5 wrong of 10 words said, 3 turns" },
    ]);
    expect(scores.headline).toEqual([
      {
        measure: "tcpWER",
        meaning: wrong,
        limit: null,
        byRow: [
          { row: "Short reply", figures: [{ name: "share", value: "0.25", beyond: false }] },
          { row: "Plain turns", figures: [{ name: "share", value: "0.5", beyond: false }] },
        ],
      },
      {
        measure: "First shown",
        meaning: first,
        limit: "1 s or less, typical and slowest",
        byRow: [
          { row: "Short reply", figures: [{ name: "typical", value: "0.8 s", beyond: false }] },
          { row: "Plain turns", figures: [{ name: "typical", value: "1.4 s", beyond: true }] },
        ],
      },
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

    expect(groups.map(({ kind, open, flags }) => [kind, open, flags.map(({ flag }) => flag)])).toEqual([
      ["Missed words", true, [missedHi, missedThere]],
      ["Wrong person", false, [wrongPerson]],
      ["Misheard", false, [misheardHi]],
    ]);
    expect(groups.map(({ newCount }) => newCount)).toEqual([1, 1, 0]);
  });

  test("a count used as a filter lists only its Flags, the worst kind of them open, and leaves every count", () => {
    const fixed = flagsShown(run, new Set(["fixed"] as const));

    expect(fixed.groups.map(({ kind, open, flags }) => [kind, open, flags.map(({ flag }) => flag)])).toEqual([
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

  test("a Flag's card says its status and kind, what was said, and what each side showed in its place", () => {
    expect(flagCard(wrongPerson, "hearing")).toEqual({
      title: "NEW · Wrong person",
      said: "A: hello",
      showed: [
        ["Before the change", "voice 1: hello"],
        ["After the change", "voice 2: hello"],
      ],
    });
    expect(flagCard(missedThere, "hearing").showed).toEqual([
      ["Before the change", "nothing"],
      ["After the change", "nothing"],
    ]);
    expect(flagCard(misheardHi, "hearing")).toEqual({
      title: "FIXED · Misheard",
      said: "B: hi",
      showed: [
        ["Before the change", "voice 2: high"],
        ["After the change", "voice 1: um"],
      ],
    });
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

  // On a 400 px slider of 20 s the clip's ticks sit at 20 px, 30 px, and two at 100 px.
  test("hovering the slider snaps to the nearest tick within 9 px, and to none farther", () => {
    const ticked = ticks(run, "two-people-1", EVERY_STATUS, 20);
    const awayFromHandle = 100;
    expect(tickHovered(ticked, { x: 26, y: 0 }, 400, awayFromHandle)?.flag).toBe(missedThere);
    expect(tickHovered(ticked, { x: 92, y: 0 }, 400, awayFromHandle)?.flag).toBe(missedHi);
    expect(tickHovered(ticked, { x: 39, y: 0 }, 400, awayFromHandle)).toBeNull();
  });

  test("inside the handle's circle the handle wins over a tick, though the tick above and below it still snaps", () => {
    const ticked = ticks(run, "two-people-1", EVERY_STATUS, 20);
    const handleAtThirtyPx = 7.5;
    expect(tickHovered(ticked, { x: 26, y: 0 }, 400, handleAtThirtyPx)).toBeNull();
    expect(tickHovered(ticked, { x: 30, y: -12 }, 400, handleAtThirtyPx)?.flag).toBe(missedThere);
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
  test("each voice shown says the speaker it was, and a speaker given no voice and no word is never shown", () => {
    expect(whoIsWho(clip)).toEqual({
      voices: [{ voice: "Voice 2", speaker: "A", split: "" }],
      neverShown: ["B"],
      shownUnderOthers: [],
    });
  });

  test("a speaker shown as several voices is split, and one whose words showed only as others' voices says so", () => {
    const split: WatchedClip = {
      ...clip,
      who_is_who: [
        { speaker: "A", voices: ["voice 4", "voice 1", "voice 10"], words_shown: 12 },
        { speaker: "B", voices: [], words_shown: 2 },
        { speaker: "C", voices: ["voice 2"], words_shown: 5 },
      ],
    };

    expect(whoIsWho(split)).toEqual({
      voices: [
        { voice: "Voice 1", speaker: "A", split: "split: same person as Voice 4 and Voice 10" },
        { voice: "Voice 2", speaker: "C", split: "" },
        { voice: "Voice 4", speaker: "A", split: "split: same person as Voice 1 and Voice 10" },
        { voice: "Voice 10", speaker: "A", split: "split: same person as Voice 1 and Voice 4" },
      ],
      neverShown: [],
      shownUnderOthers: ["B"],
    });
  });
});

// A Translation run: three stretches of two Test meetings. The first, after the change, holds four Clauses in the order
// said: "Was exercise in", said by 1 s, explained rather than translated, showing 2.4 s later; "to", said by 2.5 s,
// showing 4 s later; "the meeting", said by 4 s, showing 12.5 s later; and "the meeting" again, said by 6 s, showing 3 s
// later.
const translationRun = translationSample as unknown as WatchedTranslationRun;
const stretch = translationRun.after.stretches[0] as WatchedStretch;

describe("The title bar, on a Translation run", () => {
  test("its route switch offers only the route the run played", () => {
    expect(routesPlayed(translationRun)).toEqual(["Translation"]);
    expect(routesPlayed(run)).toEqual(["Hearing"]);
  });

  test("offers each stretch the run played to just watch, under its Test meeting, by when in the meeting it ran", () => {
    expect(pickerPrompt(translationRun)).toBe("Or just watch a stretch…");
    expect(pickerPrompt(run)).toBe("Or just watch a clip…");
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
    const screen = stretchShown(stretch).screenAt(at);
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
    expect(stretchShown(stretch).end).toBeCloseTo(19.06);
    expect(stretchShown(translationRun.after.stretches[1] as WatchedStretch).end).toBe(10);
  });
});

describe("The Translation panel", () => {
  const rowsAt = (at: number) => stretchShown(stretch).rowsAt(at);

  test("has one row per Clause in the order said, each bar drawn from zero on a 10 s scale, the guides at 3 s and 5 s", () => {
    expect(TOOK_TO_APPEAR_GUIDES).toEqual([
      { seconds: 3, at: 30 },
      { seconds: 5, at: 50 },
    ]);
    expect(rowsAt(20).rows.map(({ english, bar }) => [english, bar.width])).toEqual([
      ["Was exercise in", 24],
      ["to", 40],
      ["the meeting", 100],
      ["the meeting", 30],
    ]);
  });

  test("colours a wait green to 3 s, amber to 5 s and red past, and fades only a bar over 10 s at its end", () => {
    expect(rowsAt(20).rows.map(({ bar }) => [bar.colour, bar.fades])).toEqual([
      ["green", false],
      ["amber", false],
      ["red", true],
      ["green", false],
    ]);
  });

  test("says each wait in seconds, marking one over 5 s", () => {
    expect(rowsAt(20).rows.map(({ wait }) => [wait.text, wait.slow])).toEqual([
      ["2.4 s", false],
      ["4.0 s", false],
      ["12.5 s", true],
      ["3.0 s", false],
    ]);
  });

  test("shows • • • for a Clause said but not yet on the phone, and the Korean once it is", () => {
    expect(rowsAt(5).rows.map(({ korean, said }) => [korean, said])).toEqual([
      ["Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요", true],
      ["• • •", true],
      ["• • •", true],
      ["그 회의", false],
    ]);
    expect(rowsAt(6.5).rows[1]?.korean).toBe("to");
  });

  test("draws the now line under the last Clause said by the moment, above every row before any is said", () => {
    expect(rowsAt(0).nowAfter).toBe(-1);
    expect(rowsAt(1).nowAfter).toBe(0);
    expect(rowsAt(5).nowAfter).toBe(2);
    expect(rowsAt(6).nowAfter).toBe(3);
  });

  test("reads each Meaning score in plain words, coloured, the score itself beside", () => {
    expect(rowsAt(20).rows.map(({ drift }) => [drift.words, drift.colour, drift.score])).toEqual([
      ["strayed", "red", "8.7"],
      ["kept", "green", "1.2"],
      ["a little off", "amber", "3.5"],
      ["kept", "green", "0.5"],
    ]);
  });
});

describe("The whole run, before → after", () => {
  test("its heading counts the figures that got better, worse and stayed about the same", () => {
    expect(wholeRun(run).heading).toBe("1 better · 1 worse · 2 about the same");
  });

  test("its figures are grouped by row, in the order the comparison gives them", () => {
    expect(
      wholeRun(run).groups.map((group) => [group.row, group.marks.map((mark) => `${mark.name} ${mark.moved}`)]),
    ).toEqual([
      ["short reply", ["tcpWER, share better", "First shown, typical worse"]],
      ["plain turns", ["tcpWER, share about the same", "First shown, typical about the same"]],
    ]);
  });
});

// The Translation sample's Flags: in the stretch from 25:30, "Was exercise in" explained, and its meaning strayed,
// new; "to" left in English and the first "the meeting" slow, still there; in the stretch from 26:40, "yes" slow, fixed.
const [explained, strayed, leftInEnglish, slowMeeting, slowYes] = translationRun.flags as [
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
      ["Slow to appear", 16.5, "EN2002a · 25:46", "the meeting → 회의"],
      ["Slow to appear", 7, "EN2002a · 26:47", "yes → 네"],
      ["Left in English", 6.5, "EN2002a · 25:36", "to → to"],
    ]);
  });

  test("a Flag's card sets its English, Korean after and Korean before side by side, flagged on either side or not", () => {
    expect(flagCard(explained, "translation")).toEqual({
      title: "NEW · Haiku explained instead of translating",
      said: "Was exercise in",
      showed: [
        ["Korean after", "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요"],
        ["Korean before", "운동하고 있었어"],
      ],
    });
    expect(flagCard(slowYes, "translation").showed).toEqual([
      ["Korean after", "네"],
      ["Korean before", "네"],
    ]);
    expect(flagCard({ ...strayed, before: null }, "translation").showed).toEqual([
      ["Korean after", "Was exercise in 그대로 번역하면 '운동 중이었다'가 아니라 문장이 끊긴 것 같아요"],
      ["Korean before", "no Clause said like it"],
    ]);
  });

  test("the slider ticks each Flag of the stretch watched where its Clause first showed", () => {
    expect(ticks(translationRun, "EN2002a 1530.25", EVERY_STATUS, 20).map(({ share, flag }) => [share, flag])).toEqual([
      [17, explained],
      [17, strayed],
      [32.5, leftInEnglish],
      [82.5, slowMeeting],
    ]);
    expect(ticks(translationRun, "EN2002a 1600", EVERY_STATUS, 10).map(({ flag }) => flag)).toEqual([slowYes]);
  });
});
