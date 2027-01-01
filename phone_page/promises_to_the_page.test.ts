import { describe, expect, test } from "vitest";
import scripts from "../src/voicewell/test_hosting/promises_to_the_page.json" with { type: "json" };
import type { Asked } from "./page/src/core/front_desk";
import { asks } from "./page/src/wire/front_desk_asks";
import { fieldsOf, isOne, type OneOf } from "./page/src/wire/read";
import { PlayedFrontDesk } from "./played_orders/front_desk";
import { accountId, bookClub, SAMS_SIGN_IN, trial, voiceId } from "./played_page";

const EVERY_ASK: readonly OneOf<Asked>[] = Object.values(asks).map(({ asked }) => asked);

const isAName = (value: unknown): value is string => typeof value === "string" && value.startsWith("<");

class Names {
  readonly #stoodFor = new Map<string, unknown>([
    ["<Sam's sign-in>", SAMS_SIGN_IN],
    ["<Sam>", accountId(1)],
    ["<Ida>", accountId(2)],
    ["<Trial>", trial.id],
    ["<Book club>", bookClub.id],
    ["<Bob>", voiceId("bob")],
    ["<Ann>", voiceId("ann")],
  ]);

  filledInto(asked: object): Asked {
    const filled = Object.fromEntries(
      Object.entries(asked).map(([field, value]) => [field, isAName(value) ? this.#filled(value) : value]),
    );
    const ask = EVERY_ASK.find((each) => isOne(filled, each));
    if (ask === undefined || !isOne(filled, ask)) {
      throw new Error(`The page never asks ${JSON.stringify(filled)}`);
    }
    return filled;
  }

  fit({ expected, answer }: { readonly expected: unknown; readonly answer: unknown }): boolean {
    if (isAName(expected)) {
      return this.#fits(expected, answer);
    }
    if (Array.isArray(expected)) {
      return (
        Array.isArray(answer) &&
        answer.length === expected.length &&
        expected.every((each, at) => this.fit({ expected: each, answer: answer[at] }))
      );
    }
    if (typeof expected === "object" && expected !== null) {
      const given = fieldsOf(answer);
      return Object.entries(expected).every(([field, value]) => this.fit({ expected: value, answer: given[field] }));
    }
    return expected === answer;
  }

  #filled(name: string): unknown {
    const known = this.#stoodFor.get(name) ?? name;
    this.#stoodFor.set(name, known);
    return known;
  }

  #fits(name: string, answer: unknown): boolean {
    if (!(this.#stoodFor.has(name) || [...this.#stoodFor.values()].includes(answer))) {
      this.#stoodFor.set(name, answer);
    }
    return this.#stoodFor.get(name) === answer;
  }
}

type Step = (typeof scripts)[number]["steps"][number];

function answered(desk: PlayedFrontDesk, asked: Asked): unknown {
  const [whenAllGoesWell] = desk.waysToAnswer(asked);
  return whenAllGoesWell?.answer();
}

function happens(desk: PlayedFrontDesk, what: string): void {
  const possible = desk.mayHappen().find(({ says }) => says === what);
  if (possible === undefined) {
    throw new Error(`This can't happen now: ${what}`);
  }
  possible.happens();
}

function brokenAt(step: Step, desk: PlayedFrontDesk, names: Names): object | null {
  if ("happens" in step) {
    happens(desk, step.happens);
    return null;
  }
  const answer = answered(desk, names.filledInto(step.asks));
  return names.fit({ expected: step.answer, answer }) ? null : { ...step, butAnswered: answer };
}

function firstBroken(desk: PlayedFrontDesk, steps: readonly Step[]): object | null {
  const names = new Names();
  return steps.reduce<object | null>((broken, step) => broken ?? brokenAt(step, desk, names), null);
}

describe.each(["voicewell.stream", "a Local session"])("the played Front desk, for %s", (host) => {
  test.each(scripts.filter(({ hosts }) => hosts.includes(host)))("$promise", ({ steps }) => {
    const desk = new PlayedFrontDesk({
      isOwnMachine: host === "a Local session",
      isTranslated: true,
      sellsCredits: true,
    });

    expect(firstBroken(desk, steps)).toBeNull();
  });
});
