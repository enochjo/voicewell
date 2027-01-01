import type { Happening } from "../page/src/core/happening";
import { read } from "../page/src/wire/read";
import { toPhone } from "../page/src/wire/session_messages";
import { type DeskGiven, PlayedFrontDesk } from "./front_desk";
import { answerTo } from "./happenings";
import { type Opening, PlayedPhone } from "./phone";
import type { Possible } from "./possible";
import { type Broken, PromisesKept } from "./promises";

export interface Cast extends Opening {
  readonly who: string;
  readonly desk: DeskGiven;
  readonly begins: readonly string[];
  readonly orders: number;
}

interface Order {
  readonly happened: readonly string[];
  readonly thenWell: readonly string[];
  readonly broken: Broken | null;
}

class BrokenPromise extends Error {
  readonly broken: Broken;

  constructor(broken: Broken) {
    super(broken.promise);
    this.broken = broken;
  }
}

function keep(broken: Broken | null): void {
  if (broken !== null) {
    throw new BrokenPromise(broken);
  }
}

const brokenBy = (failure: unknown): Broken =>
  failure instanceof BrokenPromise ? failure.broken : { promise: "Nothing the page offers throws", saw: `${failure}` };

type Next = (may: readonly Possible[], step: number) => Possible | "skipped" | null;

const ENOUGH_TO_GO_WELL = 100;

function played(cast: Cast, { next, sees }: { readonly next: Next; readonly sees: (happening: Happening) => void }) {
  const happened: string[] = [];
  const thenWell: string[] = [];
  const order = { happened, thenWell };
  let promises = new PromisesKept();
  try {
    const desk = new PlayedFrontDesk(cast.desk);
    const phone = new PlayedPhone(cast, desk, {
      sees: (moment) => {
        sees(moment.happening);
        keep(promises.brokenAt(moment));
      },
      seesOpenedAgain: (pages) => {
        keep(promises.brokenByOpeningAgain(pages));
        promises = new PromisesKept();
      },
    });
    for (let step = 0, chosen = next(phone.mayHappen(), 0); chosen !== null; chosen = next(phone.mayHappen(), step)) {
      step += 1;
      if (chosen !== "skipped") {
        happened.push(chosen.says);
        phone.happens(chosen);
      }
    }
    while (thenWell.length < ENOUGH_TO_GO_WELL) {
      const well = phone.mayHappen().find(({ how }) => how === "helps");
      if (well === undefined) {
        break;
      }
      thenWell.push(well.says);
      phone.happens(well);
    }
    keep(promises.brokenOnceAllWentWell(phone.now, desk.sessions));
    return { ...order, broken: null };
  } catch (failure) {
    return { ...order, broken: brokenBy(failure) };
  }
}

const LARGEST = 2_147_483_647;
const MULTIPLIER = 48_271;

function lotsFrom(seed: number): () => number {
  let last = seed * MULTIPLIER;
  return () => {
    last = (last * MULTIPLIER) % LARGEST;
    return last / LARGEST;
  };
}

const LONGEST = 50;
const SELDOM_SHARE = 0.12;
const TAPS_SHARE = 0.5;
const LEAST_TRIED_SHARE = 0.15;

const byName =
  (names: readonly string[]): Next =>
  (may, step) => {
    const name = names[step];
    return name === undefined ? null : (may.find(({ says }) => says === name) ?? "skipped");
  };

class Tried {
  readonly #times = new Map<string, number>();

  timesOf({ says }: Possible): number {
    return this.#times.get(says) ?? 0;
  }

  add(possible: Possible): void {
    this.#times.set(possible.says, this.timesOf(possible) + 1);
  }

  leastOf(may: readonly Possible[]): Possible | undefined {
    const fewest = Math.min(...may.map((each) => this.timesOf(each)));
    return may.find((each) => this.timesOf(each) === fewest);
  }
}

function begun({ who, begins }: Cast, may: readonly Possible[], step: number): Possible {
  const found = may.find(({ says }) => says === begins[step]);
  if (found === undefined) {
    throw new Error(`${who} can't begin with: ${begins[step]}`);
  }
  return found;
}

function atRandom(cast: Cast, { seed, tried }: { readonly seed: number; readonly tried: Tried }): Next {
  const { begins } = cast;
  const lot = lotsFrom(seed);
  const pick = <One>(from: readonly One[]): One | undefined => from[Math.floor(lot() * from.length)];
  const length = begins.length + 1 + Math.floor(lot() * LONGEST);
  const bySort = (may: readonly Possible[]) => {
    const isSeldom = lot() < SELDOM_SHARE;
    const isTap = lot() < TAPS_SHARE;
    const likely = may.filter(({ how }) => (how === "seldom") === isSeldom);
    const sorts = [...new Set(likely.map((each) => each.sort))];
    const preferred = sorts.filter((each) => each.startsWith("taps ") === isTap);
    const sort = pick(preferred.length === 0 ? sorts : preferred);
    return pick(likely.filter((each) => each.sort === sort));
  };
  return (may, step) => {
    if (step >= length) {
      return null;
    }
    if (step < begins.length) {
      return begun(cast, may, step);
    }
    const chosen = lot() < LEAST_TRIED_SHARE ? tried.leastOf(may) : bySort(may);
    const first = may.find(({ says }) => says === chosen?.says);
    if (first === undefined) {
      return "skipped";
    }
    tried.add(first);
    return first;
  };
}

const LEFT_OUT_AT_ONCE = [8, 4, 2, 1];

function shortened(cast: Cast, found: Order): Order {
  const { happened, broken } = found;
  for (const names of LEFT_OUT_AT_ONCE.flatMap((many) => happened.map((_, at) => happened.toSpliced(at, many)))) {
    const order = played(cast, { next: byName(names), sees: () => undefined });
    if (order.broken?.promise === broken?.promise && order.happened.length < happened.length) {
      return shortened(cast, order);
    }
  }
  return found;
}

function story({ who }: Cast, { happened, thenWell, broken }: Order): string {
  const steps = happened.map((says, at) => `  ${at + 1}. ${says}`);
  const ending = thenWell.length === 0 ? [] : ["Then all goes well:", ...thenWell.map((says) => `  ${says}`)];
  return [`${broken?.promise}. Instead: ${broken?.saw}`, `${who}:`, ...steps, ...ending].join("\n");
}

export interface Met {
  readonly happenings: ReadonlySet<string>;
  readonly answers: ReadonlySet<string>;
  readonly messages: ReadonlySet<string>;
}

export function randomOrders(casts: readonly Cast[]): Met {
  const [happenings, answers, messages] = [new Set<string>(), new Set<string>(), new Set<string>()];
  const sees = (happening: Happening) => {
    happenings.add(happening.kind);
    if (happening.kind === "front_desk_answered") {
      answers.add(`${happening.asked.kind}: ${answerTo(happening)?.kind ?? "nothing"}`);
    }
    if (happening.kind === "message_arrived") {
      messages.add(read(happening.text, toPhone)?.kind ?? "nothing");
    }
  };
  const tried = new Tried();
  for (const cast of casts) {
    for (let seed = 1; seed <= cast.orders; seed += 1) {
      const order = played(cast, { next: atRandom(cast, { seed, tried }), sees });
      if (order.broken !== null) {
        throw new Error(story(cast, shortened(cast, order)));
      }
    }
  }
  return { happenings, answers, messages };
}
