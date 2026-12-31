import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { forgetting } from "./page/src/core/kept";
import type { ModelKind } from "./page/src/core/sign_in";
import { speechModelsShown } from "./page/src/core/speech_models";
import { openShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { SpeechModels } from "./page/src/wire/front_desk_asks";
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
const priced = ({ hourly_price, ...sizes }: Omit<SpeechModels, "kind"> & { readonly hourly_price: string | null }) =>
  ({ kind: "priced_speech_models", speech_models: pairOf(sizes), hourly_price }) as const;
const offer = {
  kind: "speech_models_offered",
  usual: pairOf({ ctc: "3B", llm: "1B" }),
  highest_hourly_price: "$0.90",
  pairs: [
    priced({ ctc: "3B", llm: "1B", hourly_price: "$0.25" }),
    priced({ ctc: "3B", llm: "7B", hourly_price: "$0.60" }),
    priced({ ctc: "7B", llm: "1B", hourly_price: "$0.28" }),
    priced({ ctc: "7B", llm: "7B", hourly_price: null }),
  ],
} as const;
const offeredTo = (page: PageHeld) => pageAfter(page, answered(seeSpeechModels, offer)).page;
const biggestTapped = (page: PageHeld, of: ModelKind) =>
  pageAfter(page, { kind: "model_size_chosen", of, size: "7B" }).page;
const startAskedOn = (page: PageHeld) =>
  pageAfter(page, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 }).effects.find(
    ({ kind }) => kind === "ask_front_desk",
  );

describe("Choosing the speech models", () => {
  test("Start has no Models until there is a Group to start a session for", () => {
    const [none, some] = [signedInAsSam({ groups: [] }).page, samsPage()].map(offeredTo).map(openShown);

    expect([none?.leaf, some?.leaf]).toEqual([null, "models"]);
  });

  test("Models shows today's pair closed, and what the pair chosen costs, and may at most, once open", () => {
    const page = offeredTo(samsPage());
    const open = pageAfter(page, { kind: "panel_tapped", opens: "models" });
    const bigger = biggestTapped(open.page, "llm");

    expect(openShown(page)).toMatchObject({ panel: null, leaf: "models" });
    expect(speechModelsShown(page)?.named).toBe("CTC 3B, LLM 1B");
    expect(open.effects).toEqual([asking(seeSpeechModels)]);
    expect(speechModelsShown(open.page)?.price).toMatch(/\$0\.25.*\$0\.90/);
    expect(openShown(bigger).panel).toBe("models");
    expect(speechModelsShown(bigger)).toMatchObject({
      named: "CTC 3B, LLM 7B",
      kinds: [
        {
          name: "CTC",
          sizes: [
            { size: "3B", chosen: true },
            { size: "7B", chosen: false },
          ],
        },
        {
          name: "LLM",
          sizes: [
            { size: "1B", chosen: false },
            { size: "7B", chosen: true },
          ],
        },
      ],
      price: expect.stringContaining("$0.60"),
    });
    expect(speechModelsShown(biggestTapped(bigger, "ctc"))?.price).not.toContain("$");
  });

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
    expect(speechModelsShown(offeredTo(next))?.named).toBe("CTC 7B, LLM 7B");
  });

  test("a remembered pair no longer offered gives way to the usual one", () => {
    const page = offeredTo(
      signedInAsSam(
        {},
        { lastStart: { group: bookClub, speaks: "eng_Latn", speechModels: pairOf({ ctc: "300M", llm: "300M" }) } },
      ).page,
    );

    expect(speechModelsShown(page)?.named).toBe("CTC 3B, LLM 1B");
    expect(startAskedOn(page)).toEqual(asking({ ...start, group: bookClub.id, host_key: NEXT_HOST_KEY }));
  });

  test("where the Front desk offers no choice, or hasn't answered, Start has no Models and still starts", () => {
    const unanswered = pageAfter(samsPage(), answered(seeSpeechModels, null));
    const notOffered = pageAfter(samsPage(), answered(seeSpeechModels, { kind: "speech_models_not_offered" }));

    expect(unanswered.effects).toEqual([asking(seeSpeechModels, 2)]);
    expect(notOffered.effects).toEqual([]);
    for (const { page } of [unanswered, notOffered]) {
      expect(speechModelsShown(page)).toBeNull();
      expect(openShown(page).leaf).toBeNull();
      expect(startAskedOn(page)).toEqual(asking({ ...start, host_key: NEXT_HOST_KEY }));
    }
  });
});
