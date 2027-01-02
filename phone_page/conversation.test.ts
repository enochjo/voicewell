import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { sessionShown } from "./page/src/core/session";
import { pageAfter } from "./page/src/core/whole_page";
import { changesShown } from "./page/src/core/word_changes";
import { lineShown, partsShown, plain, typingShown, type WordShown } from "./page/src/core/words";
import {
  bubbleOf,
  caughtUp,
  conversationOf,
  feedOf,
  hostRecording,
  noticeOn,
  readyToRecord,
  saidBy,
  something,
  sure,
  told,
  turn,
} from "./played_page";

describe("Showing Bubbles", () => {
  test("a Bubble sent again is replaced in place, and goes when it ends", () => {
    const two = told(readyToRecord().page, [
      bubbleOf({ id: 0, caption: "좋은" }),
      bubbleOf({ id: 1, caption: "네" }),
    ]).page;
    const grown = told(two, [bubbleOf({ id: 0, caption: "좋은 아침입니다" })]).page;
    const ended = told(grown, [{ kind: "bubble_gone", id: 0 }]).page;

    expect(feedOf(conversationOf(grown))).toEqual(["좋은 아침입니다", "네"]);
    expect(feedOf(conversationOf(ended))).toEqual(["네"]);
  });

  test("a caption found to be someone else's shows under them, and a name that changed is marked for a moment", () => {
    const four = told(readyToRecord().page, [
      bubbleOf({ id: 0, caption: "좋은" }),
      bubbleOf({ id: 1, caption: "아침" }),
      bubbleOf({ id: 2, caption: "네" }),
      bubbleOf({ id: 3, caption: "그래요" }),
      saidBy(1, 0),
      saidBy(2, 1, 2),
    ]).page;
    const joined = told(four, [saidBy(1, 1, 3)]);
    const later = joined.effects.flatMap((effect) => (effect.kind === "later" ? [effect.happening] : []));
    const after = later.reduce((page, happening) => pageAfter(page, happening).page, joined.page);
    const marked = (page: PageHeld) =>
      conversationOf(page).feed.map(({ bubble }) => [bubble.voice?.name, bubble.voice?.corrected]);

    expect(feedOf(conversationOf(joined.page))).toEqual(["좋은", "아침", "네", "그래요"]);
    expect(marked(joined.page)).toEqual([
      ["Voice 1", false],
      ["Voice 1", true],
      ["Voice 2", false],
      ["Voice 1", false],
    ]);
    expect(marked(after)).toEqual([
      ["Voice 1", false],
      ["Voice 1", false],
      ["Voice 2", false],
      ["Voice 1", false],
    ]);
  });

  test("nothing is said above the Bubbles, but that nothing is translated", () => {
    const { page } = hostRecording();

    expect(noticeOn(page)).toBeNull();
    expect(noticeOn(told(page, [{ kind: "not_translated" }]).page)).toEqual(something);
  });

  test("what an older session still tells of people joining changes nothing", () => {
    const { page } = hostRecording();
    const joined = { kind: "languages_changed", change: "joined", language: "kor_Hang", yours: false };

    expect(told(page, [joined])).toEqual({ page, effects: [] });
  });
});

const saying = (heard: string) =>
  ({ ...bubbleOf({ id: 0, caption: "" }), heard: sure(heard), progress: "on_its_way" }) as const;
const translation = ({ caption, heard }: { readonly caption: string; readonly heard: string }) =>
  ({ ...bubbleOf({ id: 0, caption }), heard: sure(heard) }) as const;
const originalOn = (page: PageHeld) => {
  const [first] = sessionShown(page).conversation?.feed ?? [];
  const original = first?.bubble.original ?? null;
  return original === null ? null : { words: plain(original.words), shown: original.shown };
};

describe("What a Bubble says", () => {
  test("a Bubble shows that more is coming until its caption is written", () => {
    const { page } = told(readyToRecord().page, [saying("sorry the trane")]);
    const done = told(page, [bubbleOf({ id: 0, caption: "Sorry, the train" })]).page;

    expect(conversationOf(page).feed).toMatchObject([{ bubble: { unfinished: true } }]);
    expect(conversationOf(done).feed).toMatchObject([{ bubble: { unfinished: false } }]);
  });

  test("words show as they are heard, then their translation takes their place", () => {
    const heard = told(readyToRecord().page, [saying("good morning")]).page;
    const settled = told(heard, [saying("good morning everyone")]).page;
    const translated = told(settled, [
      translation({ caption: "좋은 아침이에요 여러분", heard: "Good morning everyone." }),
    ]).page;

    expect(feedOf(conversationOf(heard))).toEqual(["good morning"]);
    expect(feedOf(conversationOf(settled))).toEqual(["good morning everyone"]);
    expect(feedOf(conversationOf(translated))).toEqual(["좋은 아침이에요 여러분"]);
  });

  test("the first of several Bubbles in a row by one person says who it is, and the rest carry on", () => {
    const { page } = told(readyToRecord().page, [
      bubbleOf({ id: 0, caption: "좋은" }),
      bubbleOf({ id: 1, caption: "아침" }),
      bubbleOf({ id: 2, caption: "네" }),
      saidBy(1, 0, 1),
      saidBy(2, 2),
    ]);

    expect(conversationOf(page).feed).toMatchObject([{ opensRun: true }, { opensRun: false }, { opensRun: true }]);
  });

  test("a Bubble that couldn't be translated says so, and no other does", () => {
    const { page } = told(readyToRecord().page, [
      { ...saying("good morning"), progress: "not_captioned" },
      bubbleOf({ id: 1, caption: "안녕하세요" }),
    ]);

    const feed = conversationOf(page).feed;
    expect(feedOf(conversationOf(page))).toEqual(["good morning", "안녕하세요"]);
    expect(feed).toMatchObject([{ bubble: { notCaptioned: something } }, { bubble: { notCaptioned: null } }]);
  });

  test("a caption the end of the session cut short stands as it is", () => {
    const cutShort = { caption: "표가 15달러였어요. so i", heard: "the ticket was fifteen dollars so i" };
    const { page } = told(readyToRecord().page, [
      caughtUp,
      { ...bubbleOf({ id: 0, caption: cutShort.caption }), heard: sure(cutShort.heard), progress: "not_captioned" },
    ]);

    expect(feedOf(conversationOf(page))).toEqual([cutShort.caption]);
    expect(originalOn(page)).toEqual({ words: cutShort.heard, shown: false });
    expect(conversationOf(page).feed).toMatchObject([{ bubble: { notCaptioned: null } }]);
  });
});

describe("Seeing the words as heard", () => {
  test("tapping a translated Bubble shows the words as heard, and tapping it again puts them away", () => {
    const { page } = told(readyToRecord().page, [
      caughtUp,
      translation({ caption: "좋은 아침입니다", heard: "Good morning." }),
    ]);
    const tapped = pageAfter(page, { kind: "bubble_tapped", bubble: turn(0) }).page;
    const tappedAgain = pageAfter(tapped, { kind: "bubble_tapped", bubble: turn(0) }).page;

    expect(originalOn(page)).toEqual({ words: "Good morning.", shown: false });
    expect(originalOn(tapped)).toEqual({ words: "Good morning.", shown: true });
    expect(originalOn(tappedAgain)).toEqual({ words: "Good morning.", shown: false });
  });

  test("the words as heard can still be seen once the session has ended", () => {
    const { page } = told(readyToRecord().page, [
      caughtUp,
      translation({ caption: "좋은 아침입니다", heard: "Good morning." }),
      { kind: "session_ended" },
    ]);

    expect(originalOn(pageAfter(page, { kind: "bubble_tapped", bubble: turn(0) }).page)).toMatchObject({ shown: true });
  });

  test("a Bubble has nothing more to show once I read another language, until it is translated again", () => {
    const { page } = told(readyToRecord().page, [
      caughtUp,
      translation({ caption: "좋은 아침입니다", heard: "Good morning." }),
      saying("Good morning."),
    ]);

    expect(originalOn(page)).toBeNull();
  });

  test("words said in my own language, or not yet translated, have nothing more to show", () => {
    const own = told(readyToRecord().page, [caughtUp, bubbleOf({ id: 0, caption: "좋은 아침입니다" })]).page;
    const carriedOn = told(own, [
      { ...bubbleOf({ id: 0, caption: "좋은 아침입니다 여러분" }), progress: "on_its_way" },
    ]).page;
    const waiting = told(readyToRecord().page, [caughtUp, saying("good morning")]).page;

    expect([own, carriedOn, waiting].map(originalOn)).toEqual([null, null, null]);
  });
});

describe("Naming a voice", () => {
  const showingVoice2 = () =>
    told(readyToRecord().page, [bubbleOf({ id: 4, caption: "네 좋아요" }), saidBy(2, 4)]).page;
  const naming = () => pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: turn(4) }).page;
  function cardOn(page: PageHeld) {
    const card = sessionShown(page).naming;
    return card === null ? null : { said: card.said, name: card.name, remember: card.remember };
  }

  test("a Voice's circle opens a card on what it said, and Save tells the session its name", () => {
    const saved = pageAfter(naming(), { kind: "name_saved", name: "Mina" });
    const named = told(saved.page, [{ kind: "voice_named", voice: 2, name: "Mina" }]).page;

    expect(cardOn(naming())).toEqual({ said: "네 좋아요", name: "", remember: true });
    expect(cardOn(saved.page)).toBeNull();
    expect(saved.effects).toEqual([
      {
        kind: "tell_session",
        connection: "text",
        message: { kind: "name_voice", bubble: turn(4), name: "Mina", remember: true },
      },
    ]);
    expect(conversationOf(named).feed[0]).toMatchObject({ bubble: { voice: { name: "Mina" } } });
    expect(cardOn(pageAfter(named, { kind: "circle_tapped", bubble: turn(4) }).page)?.name).toBe("Mina");
  });

  test("the card quotes what its Bubble says, and goes on doing so as that changes", () => {
    const heard = { ...bubbleOf({ id: 4, caption: "" }), heard: sure("good mourning"), progress: "on_its_way" };
    const { page } = told(readyToRecord().page, [heard, saidBy(2, 4)]);
    const open = pageAfter(page, { kind: "circle_tapped", bubble: turn(4) }).page;
    const translated = told(open, [
      { ...bubbleOf({ id: 4, caption: "좋은 아침이에요" }), heard: sure("Good morning.") },
    ]).page;

    expect(cardOn(open)?.said).toBe("good mourning");
    expect(cardOn(translated)?.said).toBe("좋은 아침이에요");
  });

  test("a Voice is remembered unless that is switched off, and it is on again each time the card opens", () => {
    const off = pageAfter(naming(), { kind: "remember_tapped" }).page;
    const saved = pageAfter(off, { kind: "name_saved", name: "Mina" });
    const openedAgain = pageAfter(saved.page, { kind: "circle_tapped", bubble: turn(4) }).page;

    expect(cardOn(off)?.remember).toBe(false);
    expect(cardOn(pageAfter(off, { kind: "remember_tapped" }).page)?.remember).toBe(true);
    expect(saved.effects).toMatchObject([{ message: { kind: "name_voice", name: "Mina", remember: false } }]);
    expect(cardOn(openedAgain)?.remember).toBe(true);
  });

  test("shutting the card, its Bubble going or the session ending names no one", () => {
    const shut = pageAfter(naming(), { kind: "veil_tapped" });

    expect([cardOn(shut.page), shut.effects]).toEqual([null, []]);
    expect(cardOn(told(naming(), [{ kind: "bubble_gone", id: 4 }]).page)).toBeNull();
    expect(cardOn(told(naming(), [{ kind: "session_ended" }]).page)).toBeNull();
  });
});

const written = (words: readonly WordShown[]) =>
  lineShown(words)
    .map(({ says }) => says)
    .join("");

const sureWord = (says: string, id: number): WordShown => ({ id, says, apart: true, inDoubt: false });

describe("Words that change where they stand", () => {
  function changing({
    from,
    to,
    turnsOver,
  }: {
    readonly from: string;
    readonly to: string;
    readonly turnsOver: boolean;
  }) {
    const { stages: first, typed: rest } = changesShown([], { says: sure(from), turnsOver: false });
    const shown = [...first.flat(), ...rest];
    const { stages, typed } = changesShown(shown, { says: sure(to), turnsOver });
    const stays = (stages.at(-1) ?? []).filter(({ id }) => shown.some((word) => word.id === id));
    return { stages: stages.map(written), typed: written(typed), stays: written(stays) };
  }
  const corrected = ({ from, to }: { readonly from: string; readonly to: string }) =>
    changing({ from, to, turnsOver: false });
  const translated = ({ from, to }: { readonly from: string; readonly to: string }) =>
    changing({ from, to, turnsOver: true }).stages;

  test("only a word heard differently changes, and new words are typed after the last", () => {
    expect(corrected({ from: "괜차나요 저도 방금", to: "괜찮아요. 저도 방금 왔어요." })).toEqual({
      stages: ["괜찮아요. 저도 방금"],
      typed: "왔어요.",
      stays: "저도 방금",
    });
  });

  test("words heard differently change all at once, however many take their place", () => {
    expect(corrected({ from: "it entered airforce service", to: "It entered Air Force service" })).toEqual({
      stages: ["It entered Air Force service"],
      typed: "",
      stays: "It entered service",
    });
  });

  test("a better word waits until the word before it is typed", () => {
    const [times, the, speed] = ["times", "the", "speed"].map(sureWord);
    if (times === undefined || the === undefined || speed === undefined) {
      throw new Error("Three words were written");
    }
    const lettersOf = (letters: number) =>
      typingShown([
        { word: times, letters: 5 },
        { word: the, letters },
        { word: speed, letters: 5 },
      ]).map((word) => word.letters);

    expect(lettersOf(1)).toEqual([5, 1, 0]);
    expect(lettersOf(3)).toEqual([5, 3, 5]);
  });

  test("a capital or a comma doesn't make a word a new one", () => {
    expect(corrected({ from: "sorry the train was late", to: "Sorry, the train was late." })).toEqual({
      stages: ["Sorry, the train was late."],
      typed: "",
      stays: "Sorry, the train was late.",
    });
  });

  test("a translation takes the place of the words as heard from the left, until none is left", () => {
    expect(translated({ from: "the ticket was fifty dollars", to: "표가 50달러였어요." })).toEqual([
      "표가 fifty dollars",
      "표가 50달러였어요.",
    ]);
  });

  test("words that a translation doesn't cover stand still as it takes the place of those before them", () => {
    expect(
      changing({ from: "the ticket was fifty dollars so i", to: "표가 50달러였어요. so i", turnsOver: true }),
    ).toEqual({ stages: ["표가 fifty dollars so i", "표가 50달러였어요. so i"], typed: "", stays: "so i" });
  });

  test("a translation written from the right takes the place of the words as heard all at once", () => {
    expect(translated({ from: "good morning everyone", to: "صباح الخير جميعًا" })).toEqual(["صباح الخير جميعًا"]);
  });

  test("a translation that only quotes Arabic still comes from the left", () => {
    expect(translated({ from: "he said hello", to: "Dijo مرحبا" })).toEqual(["Dijo hello", "Dijo مرحبا"]);
  });

  test("Khmer changes word by word, though it has no spaces", () => {
    const { stages, stays } = corrected({ from: "ខ្ញុំទៅសាលា", to: "ខ្ញុំមកសាលា" });

    expect(stages).toEqual(["ខ្ញុំមកសាលា"]);
    expect(stays).toBe("ខ្ញុំសាលា");
  });
});

describe("Words in doubt", () => {
  test.each([
    { before: "现在", doubted: "十二点", after: "。", faded: "十二点。" },
    { before: "「", doubted: "駅", after: "」です", faded: "「駅」" },
  ])(
    "$before$doubted$after fades its words in doubt with the marks beside them",
    ({ before, doubted, after, faded }) => {
      const shown = partsShown([
        { kind: "part", says: before, in_doubt: false },
        { kind: "part", says: doubted, in_doubt: true },
        { kind: "part", says: after, in_doubt: false },
      ]);

      expect(shown.filter(({ inDoubt }) => inDoubt).map(({ says }) => says)).toEqual([faded]);
    },
  );

  test("a word stays in doubt as it is typed and once it stands, and no part of a word is in doubt alone", () => {
    const says = [
      { kind: "part", says: "I paid ", in_doubt: false },
      { kind: "part", says: "nine", in_doubt: true },
      { kind: "part", says: "ty, they said", in_doubt: false },
    ] as const;
    const { typed } = changesShown([], { says, turnsOver: false });

    expect(typed.map((word) => word.inDoubt)).toEqual([false, false, true, false, false]);
    expect(lineShown(typed)).toEqual([
      { says: "I paid", inDoubt: false },
      { says: " ninety,", inDoubt: true },
      { says: " they said", inDoubt: false },
    ]);
  });
});
