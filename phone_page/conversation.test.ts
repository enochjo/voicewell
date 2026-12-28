import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { sessionShown } from "./page/src/core/session";
import { pageAfter } from "./page/src/core/whole_page";
import {
  bubbleOf,
  conversationOf,
  feedOf,
  hostRecording,
  languagesTold,
  readyToRecord,
  something,
  told,
} from "./played_page";

describe("Showing Bubbles", () => {
  test("a Bubble sent again is replaced in place, and goes when it ends", () => {
    const two = told(readyToRecord().page, [
      bubbleOf({ id: 0, voice: null, caption: "좋은" }),
      bubbleOf({ id: 1, voice: 2, caption: "네" }),
    ]).page;
    const grown = told(two, [bubbleOf({ id: 0, voice: 1, caption: "좋은 아침입니다" })]).page;
    const ended = told(grown, [{ kind: "bubble_gone", id: 0 }]).page;

    expect(feedOf(conversationOf(grown))).toEqual(["좋은 아침입니다", "네"]);
    expect(feedOf(conversationOf(ended))).toEqual(["네"]);
  });

  test("a caption found to be someone else's shows under them, and a name that changed is marked for a moment", () => {
    const four = told(readyToRecord().page, [
      bubbleOf({ id: 0, voice: 1, caption: "좋은" }),
      bubbleOf({ id: 1, voice: 2, caption: "아침" }),
      bubbleOf({ id: 2, voice: 2, caption: "네" }),
      bubbleOf({ id: 3, voice: null, caption: "그래요" }),
    ]).page;
    const joined = told(four, [{ kind: "said_by", voice: 1, bubbles: [0, 1, 3] }]);
    const later = joined.effects.flatMap((effect) => (effect.kind === "later" ? [effect.happening] : []));
    const after = later.reduce((page, happening) => pageAfter(page, happening).page, joined.page);
    const marked = (page: PageHeld) =>
      conversationOf(page).feed.map(
        (item) => item.kind === "bubble" && [item.bubble.voice?.name, item.bubble.voice?.corrected],
      );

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

  test("the Host's feed says the Group's Voices couldn't be loaded", () => {
    expect(feedOf(conversationOf(told(hostRecording().page, [{ kind: "voices_not_read" }]).page))).toEqual([something]);
  });

  test("the feed says who joined, changed language or left", () => {
    const { page } = told(hostRecording().page, [
      languagesTold(["eng_Latn"], { change: "joined", language: "eng_Latn", yours: true }),
      languagesTold(["eng_Latn", "kor_Hang"], { change: "joined", language: "kor_Hang", yours: false }),
      languagesTold(["kor_Hang", "khm_Khmr"], { change: "changed", language: "khm_Khmr", yours: true }),
      languagesTold(["khm_Khmr"], { change: "changed", language: "spa_Latn", yours: false }),
      languagesTold([], { change: "left", language: "khm_Khmr", yours: false }),
    ]);

    const named = feedOf(conversationOf(page)).map((note) => note.match(/한국어|ខ្មែរ|English|Español/g));
    expect(named).toEqual([["한국어"], ["ខ្មែរ"], ["Español"], ["ខ្មែរ"]]);
  });
});

describe("What a Bubble says", () => {
  test("a Bubble shows that its speaker is still talking until they are done", () => {
    const talking = bubbleOf({ id: 0, voice: 1, caption: "" });
    const { page } = told(readyToRecord().page, [{ ...talking, speaking: true }]);
    const done = told(page, [bubbleOf({ id: 0, voice: 1, caption: "네" })]).page;

    expect(conversationOf(page).feed).toMatchObject([{ bubble: { cue: something } }]);
    expect(conversationOf(done).feed).toMatchObject([{ bubble: { cue: null } }]);
  });

  test("the first of several Bubbles in a row by one person says who it is, and the rest carry on", () => {
    const { page } = told(readyToRecord().page, [
      bubbleOf({ id: 0, voice: 1, caption: "좋은" }),
      bubbleOf({ id: 1, voice: 1, caption: "아침" }),
      bubbleOf({ id: 2, voice: 2, caption: "네" }),
    ]);

    expect(conversationOf(page).feed).toMatchObject([{ opensRun: true }, { opensRun: false }, { opensRun: true }]);
  });

  test("the words as heard show beneath a translation, and not beneath words said in my own language", () => {
    const own = bubbleOf({ id: 0, voice: 1, caption: "좋은 아침입니다" });
    const { page } = told(readyToRecord().page, [
      { ...own, heard: "good morning" },
      { ...own, id: 1 },
    ]);
    const beneath = conversationOf(page).feed.map((item) => item.kind === "bubble" && item.bubble.beneath);

    expect(beneath).toEqual(["good morning", null]);
  });

  test("a Bubble that got no caption says so, and no other does", () => {
    const { page } = told(readyToRecord().page, [
      { ...bubbleOf({ id: 0, voice: 1, caption: "bonjour" }), not_captioned: true },
      bubbleOf({ id: 1, voice: 1, caption: "안녕하세요" }),
    ]);

    const feed = conversationOf(page).feed;
    expect(feed).toMatchObject([{ bubble: { notCaptioned: something } }, { bubble: { notCaptioned: null } }]);
  });
});

describe("Naming a voice", () => {
  const showingVoice2 = () =>
    told(readyToRecord().page, [
      bubbleOf({ id: 4, voice: 2, caption: "네 좋아요" }),
      bubbleOf({ id: 5, voice: null, caption: "음" }),
    ]).page;
  const naming = () => pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 4 }).page;
  function cardOn(page: PageHeld) {
    const card = sessionShown(page).naming;
    return card === null ? null : { said: card.said, name: card.name, remember: card.remember };
  }

  test("a Voice's circle opens a card on what it said, and Save tells the session its name", () => {
    const saved = pageAfter(naming(), { kind: "name_saved", name: "Mina" });
    const named = told(saved.page, [{ kind: "voice_named", voice: 2, name: "Mina" }]).page;

    expect(cardOn(naming())).toEqual({ said: "네 좋아요", name: "", remember: false });
    expect(cardOn(saved.page)).toBeNull();
    expect(saved.effects).toEqual([
      {
        kind: "tell_session",
        connection: "text",
        message: { kind: "name_voice", bubble: 4, name: "Mina", remember: false },
      },
    ]);
    expect(conversationOf(named).feed[0]).toMatchObject({ bubble: { voice: { name: "Mina" } } });
    expect(cardOn(pageAfter(named, { kind: "circle_tapped", bubble: 4 }).page)?.name).toBe("Mina");
    expect(cardOn(pageAfter(showingVoice2(), { kind: "circle_tapped", bubble: 5 }).page)).toBeNull();
  });

  test("the card shows the words as heard where there is no caption yet", () => {
    const { page } = told(readyToRecord().page, [
      { ...bubbleOf({ id: 4, voice: 2, caption: "" }), heard: "good morning", speaking: true },
    ]);

    expect(cardOn(pageAfter(page, { kind: "circle_tapped", bubble: 4 }).page)?.said).toBe("good morning");
  });

  test("a Voice is remembered only when that is switched on, which it never is as the card opens", () => {
    const on = pageAfter(naming(), { kind: "remember_tapped" }).page;
    const saved = pageAfter(on, { kind: "name_saved", name: "Mina" });
    const openedAgain = pageAfter(saved.page, { kind: "circle_tapped", bubble: 4 }).page;

    expect(cardOn(on)?.remember).toBe(true);
    expect(cardOn(pageAfter(on, { kind: "remember_tapped" }).page)?.remember).toBe(false);
    expect(saved.effects).toMatchObject([{ message: { kind: "name_voice", name: "Mina", remember: true } }]);
    expect(cardOn(openedAgain)?.remember).toBe(false);
  });

  test("shutting the card or the session ending names no one", () => {
    const shut = pageAfter(naming(), { kind: "veil_tapped" });

    expect([cardOn(shut.page), shut.effects]).toEqual([null, []]);
    expect(cardOn(told(naming(), [{ kind: "session_ended" }]).page)).toBeNull();
  });
});
