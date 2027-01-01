import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { forgetting } from "./page/src/core/kept";
import type { ModelKind } from "./page/src/core/sign_in";
import { speechModelsShown } from "./page/src/core/speech_models";
import { openShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { CardOffered, SpeechModels } from "./page/src/wire/front_desk_asks";
import {
  answered,
  asking,
  bookClub,
  FRONT_DESK,
  NEXT_HOST_KEY,
  openedAgain,
  samsAccount,
  samsPage,
  seeAccount,
  seeSpeechModels,
  signedInAsSam,
  start,
} from "./played_page";

const pairOf = (sizes: Omit<SpeechModels, "kind">) => ({ kind: "speech_models", ...sizes }) as const;
const ada = { kind: "card_offered", name: "RTX 2000 Ada", memory_gb: 16, hourly_price: "$0.24" } as const;
const rtx3090 = { kind: "card_offered", name: "RTX 3090", memory_gb: 24, hourly_price: "$0.50" } as const;
const a40 = { kind: "card_offered", name: "A40", memory_gb: 48, hourly_price: "$0.59" } as const;
const offering = (sizes: Omit<SpeechModels, "kind">, cards: readonly CardOffered[]) =>
  ({ kind: "pair_offered", speech_models: pairOf(sizes), cards }) as const;
const offer = {
  kind: "speech_models_offered",
  usual: pairOf({ ctc: "3B", llm: "1B" }),
  pairs: [
    offering({ ctc: "3B", llm: "1B" }, [ada, rtx3090, a40]),
    offering({ ctc: "3B", llm: "7B" }, [rtx3090, a40]),
    offering({ ctc: "7B", llm: "1B" }, [rtx3090, a40]),
    offering({ ctc: "7B", llm: "7B" }, [a40]),
  ],
} as const;
const offeredTo = (page: PageHeld) => pageAfter(page, answered(seeSpeechModels, offer)).page;
const biggestTapped = (page: PageHeld, of: ModelKind) =>
  pageAfter(page, { kind: "model_size_chosen", of, size: "7B" }).page;
const chosenOn = (page: PageHeld) => speechModelsShown(page)?.kinds.map(({ chosen }) => chosen);
const startAskedOn = (page: PageHeld) =>
  pageAfter(page, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 }).effects.find(
    ({ kind }) => kind === "ask_front_desk",
  );

describe("Choosing the speech models", () => {
  test("Start has no Models until there is a Group to start a session for", () => {
    const [none, some] = [signedInAsSam({ groups: [] }).page, samsPage()].map(offeredTo).map(speechModelsShown);

    expect(none).toBeNull();
    expect(some).not.toBeNull();
  });

  test("sliding either switch changes how many Cards can run the pair, the lowest price and the list", () => {
    const page = offeredTo(samsPage());
    const open = pageAfter(page, { kind: "panel_tapped", opens: "models" });
    const bigger = biggestTapped(open.page, "llm");

    expect(openShown(page).panel).toBeNull();
    expect(open.effects).toEqual([asking(seeSpeechModels)]);
    expect(chosenOn(open.page)).toEqual(["3B", "1B"]);
    expect(speechModelsShown(open.page)?.cards).toMatchObject({
      counted: expect.stringContaining("3 cards"),
      from: expect.stringContaining("$0.24/hr"),
      each: [ada, rtx3090, a40],
    });
    expect(openShown(bigger).panel).toBe("models");
    expect(chosenOn(bigger)).toEqual(["3B", "7B"]);
    expect(speechModelsShown(bigger)?.cards).toMatchObject({
      counted: expect.stringContaining("2 cards"),
      from: expect.stringContaining("$0.50/hr"),
      each: [rtx3090, a40],
    });
    expect(speechModelsShown(biggestTapped(bigger, "ctc"))?.cards).toMatchObject({
      counted: expect.stringMatching(/ 1 card$/),
      each: [a40],
    });
  });

  test("the list of Cards is closed until its row is tapped, and a second tap closes it", () => {
    const page = pageAfter(offeredTo(samsPage()), { kind: "panel_tapped", opens: "models" }).page;
    const listed = pageAfter(page, { kind: "cards_tapped" }).page;
    const closed = pageAfter(listed, { kind: "cards_tapped" }).page;

    expect([page, listed, biggestTapped(listed, "llm"), closed].map((each) => openShown(each).cardsListed)).toEqual([
      false,
      true,
      true,
      false,
    ]);
  });

  test("with no Cards known for a pair, its sizes can still be chosen and a session started", () => {
    const unread = { ...offer, pairs: offer.pairs.map((pair) => ({ ...pair, cards: [] })) };
    const page = pageAfter(samsPage(), answered(seeSpeechModels, unread)).page;
    const bigger = biggestTapped(page, "llm");

    expect(speechModelsShown(page)?.cards).toBeNull();
    expect(chosenOn(bigger)).toEqual(["3B", "7B"]);
    expect(startShown(bigger).button).toEqual({ kind: "start", ready: true });
  });
});

describe("Starting with the speech models chosen", () => {
  test("a session starts with the pair chosen, which the Phone remembers for the next", () => {
    const page = offeredTo(samsPage());
    const bigger = biggestTapped(biggestTapped(page, "llm"), "ctc");
    const started = pageAfter(bigger, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 });
    const next = pageAfter(
      openedAgain(FRONT_DESK, started, { page, effects: [forgetting(NEXT_HOST_KEY)] }).page,
      answered(seeAccount, samsAccount()),
    ).page;

    expect(startAskedOn(page)).toEqual(asking({ ...start, host_key: NEXT_HOST_KEY }));
    expect(startAskedOn(bigger)).toEqual(
      asking({ ...start, host_key: NEXT_HOST_KEY, speech_models: pairOf({ ctc: "7B", llm: "7B" }) }),
    );
    expect(startAskedOn(next)).toEqual(startAskedOn(bigger));
    expect(chosenOn(offeredTo(next))).toEqual(["7B", "7B"]);
  });

  test("a remembered pair no longer offered gives way to the usual one", () => {
    const page = offeredTo(
      signedInAsSam(
        {},
        { lastStart: { group: bookClub, speaks: "eng_Latn", speechModels: pairOf({ ctc: "300M", llm: "300M" }) } },
      ).page,
    );

    expect(chosenOn(page)).toEqual(["3B", "1B"]);
    expect(startAskedOn(page)).toEqual(asking({ ...start, group: bookClub.id, host_key: NEXT_HOST_KEY }));
  });

  test("where the Front desk offers no choice, or hasn't answered, Start has no Models and still starts", () => {
    const unanswered = pageAfter(samsPage(), answered(seeSpeechModels, null));
    const notOffered = pageAfter(samsPage(), answered(seeSpeechModels, { kind: "speech_models_not_offered" }));

    expect(unanswered.effects).toEqual([asking(seeSpeechModels, 2)]);
    expect(notOffered.effects).toEqual([]);
    for (const { page } of [unanswered, notOffered]) {
      expect(speechModelsShown(page)).toBeNull();
      expect(startAskedOn(page)).toEqual(asking({ ...start, host_key: NEXT_HOST_KEY }));
    }
  });
});
