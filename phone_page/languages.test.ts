import { describe, expect, test } from "vitest";
import { languagesShown } from "./page/src/core/languages";
import { startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import {
  asking,
  bookClub,
  groupId,
  HOST_KEY,
  hostsWayIn,
  invitedOn,
  letIn,
  progressed,
  samsPage,
  something,
  start,
  tellingLanguage,
  told,
} from "./played_page";

describe("The languages to read in", () => {
  test("ten are offered, the most wanted first", () => {
    expect(languagesShown(samsPage()).map(({ name }) => name)).toEqual([
      "English",
      "Español",
      "中文",
      "日本語",
      "한국어",
      "ខ្មែរ",
      "العربية",
      "Русский",
      "Français",
      "Українська",
    ]);
  });

  test("a phone that remembers one no longer offered asks for another, and still remembers the rest", () => {
    const speechModels = { kind: "speech_models", ctc: "3B", llm: "1B" } as const;
    const remembered = { group: bookClub, speaks: "por_Latn", speechModels } as const;
    const page = samsPage(["en-GB"], { lastStart: remembered });
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "rus_Cyrl" }).page;
    const started = pageAfter(chosen, { kind: "start_tapped", key: HOST_KEY, at: 0 });

    expect(startShown(page)).toMatchObject({
      group: { name: "Book club" },
      problem: something,
      button: { kind: "start", ready: false },
    });
    expect(startShown(chosen)).toMatchObject({ speaks: "Русский", problem: null, button: { ready: true } });
    expect(started.effects).toContainEqual(asking({ ...start, group: groupId(2), speech_models: speechModels }));
  });

  test("a Host back in a session they read in a language no longer offered chooses another, and reads on", () => {
    const lastStart = { group: bookClub, speaks: "por_Latn", speechModels: null } as const;
    const back = told(progressed(samsPage(["en-GB"], { key: HOST_KEY, lastStart }), hostsWayIn).page, [letIn]);
    const chosen = pageAfter(back.page, { kind: "speaks_chosen", language: "ukr_Cyrl" });

    expect(back.effects).toEqual([]);
    expect(invitedOn(back.page)).toMatchObject({ line: something, ready: false });
    expect(chosen.effects).toEqual([tellingLanguage("ukr_Cyrl")]);
    expect(invitedOn(chosen.page)).toMatchObject({ speaks: "Українська", ready: true });
  });
});
