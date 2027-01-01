import { expect, test } from "vitest";
import { FollowedPhone } from "./followed_phone";
import type { FollowingHappening } from "./page/src/session/following/after";
import { lotsFrom } from "./played_orders/lots";

const ORDERS = 3000;
const ACTS_IN_AN_ORDER = 40;
const MOST_BUBBLES_AT_FIRST = 30;

type Random = (below: number) => number;

interface Act {
  readonly by: "the reader" | "anyone else" | "time";
  readonly named: string;
  readonly can: (phone: FollowedPhone) => boolean;
  readonly does: (phone: FollowedPhone, random: Random) => void;
}

const isTalkedIn = ({ is }: FollowedPhone) => is.connected;
const canBeScrolled = ({ is, isCovered }: FollowedPhone) => is.connected && !isCovered;
const isLeftToTheBrowser = (phone: FollowedPhone) => isTalkedIn(phone) && !phone.is.mayBeTheReaders;
const mostlyUp = (random: Random) => random(900) - 600;

const ACTS: readonly Act[] = [
  { by: "time", named: "time passes", can: () => true, does: (phone) => phone.timePasses() },
  {
    by: "anyone else",
    named: "a Bubble comes",
    can: isTalkedIn,
    does: (phone, random) => phone.bubbleComes(1 + random(4)),
  },
  {
    by: "anyone else",
    named: "a row changes height",
    can: isTalkedIn,
    does: (phone, random) => phone.rowChanges({ place: random(100), lines: 1 + random(6) }),
  },
  {
    by: "anyone else",
    named: "the newest Bubble is taken back",
    can: isTalkedIn,
    does: (phone) => phone.bubbleGoes(0),
  },
  {
    by: "anyone else",
    named: "a Bubble is taken back, perhaps while the connection is down",
    can: () => true,
    does: (phone, random) => phone.bubbleGoes(random(MOST_BUBBLES_AT_FIRST)),
  },
  { by: "anyone else", named: "the phone turns", can: () => true, does: (phone) => phone.turns() },
  {
    by: "anyone else",
    named: "a Bubble comes, and the browser scrolls by itself",
    can: isLeftToTheBrowser,
    does: (phone, random) => {
      phone.bubbleComes(1 + random(4));
      phone.scrolls(mostlyUp(random));
    },
  },
  {
    by: "anyone else",
    named: "the browser scrolls behind the Menu",
    can: (phone) => isLeftToTheBrowser(phone) && phone.isCovered,
    does: (phone, random) => phone.scrollsBehindTheMenu(mostlyUp(random)),
  },
  { by: "anyone else", named: "the connection drops", can: isTalkedIn, does: (phone) => phone.connects(false) },
  {
    by: "anyone else",
    named: "the connection is back",
    can: ({ is }) => !is.connected,
    does: (phone) => phone.connects(true),
  },
  { by: "anyone else", named: "the Menu opens", can: canBeScrolled, does: (phone) => phone.covers(true) },
  {
    by: "anyone else",
    named: "the Menu shuts",
    can: ({ isCovered }) => isCovered,
    does: (phone) => phone.covers(false),
  },
  { by: "the reader", named: "a finger lands", can: canBeScrolled, does: (phone) => phone.lands() },
  {
    by: "the reader",
    named: "the finger swipes",
    can: (phone) => canBeScrolled(phone) && phone.is.underAFinger,
    does: (phone, random) => phone.swipes(mostlyUp(random)),
  },
  { by: "the reader", named: "the finger lifts", can: ({ is }) => is.underAFinger, does: (phone) => phone.lifts() },
  {
    by: "the reader",
    named: "the reader scrolls without a touch",
    can: (phone) => canBeScrolled(phone) && !phone.hasJustChangedSize,
    does: (phone, random) => phone.readerScrolls(mostlyUp(random)),
  },
  {
    by: "the reader",
    named: "the reader taps Latest",
    can: (phone) => canBeScrolled(phone) && phone.isPaused && !phone.is.underAFinger,
    does: (phone) => phone.tapsLatest(),
  },
];

const EVERY_HAPPENING: Readonly<Record<FollowingHappening["kind"], true>> = {
  touched: true,
  lifted: true,
  hand_moved: true,
  scrolled: true,
  resized: true,
  went_still: true,
  drawn: true,
  latest_tapped: true,
  covered: true,
  measured: true,
  stands: true,
};

function randomFrom(seed: number): Random {
  const lot = lotsFrom(seed);
  return (below) => Math.floor(lot() * below);
}

function wrongAfter(phone: FollowedPhone, by: Act["by"]): string | null {
  if (phone.is.scrolledUnderAFinger) {
    return "the page scrolled itself under a finger";
  }
  if (!canBeScrolled(phone)) {
    return null;
  }
  const wrongNow = by === "anyone else" ? phone.wrongForTheReader() : null;
  const wrongStill = by === "time" ? phone.wrongOnceStill() : null;
  phone.readsOn();
  return wrongNow ?? wrongStill;
}

function played(seed: number) {
  const random = randomFrom(seed);
  const phone = new FollowedPhone(random(MOST_BUBBLES_AT_FIRST));
  const did: string[] = [];
  for (let acts = 0; acts < ACTS_IN_AN_ORDER; acts += 1) {
    const possible = ACTS.filter(({ can }) => can(phone));
    const act = possible[random(possible.length)];
    if (act !== undefined) {
      act.does(phone, random);
      did.push(act.named);
      const wrong = wrongAfter(phone, act.by);
      if (wrong !== null) {
        return { happened: phone.happened, did, wrong };
      }
    }
  }
  return { happened: phone.happened, did, wrong: null };
}

test("in whatever order people talk, touch and scroll, the page follows the newest words or keeps the reader's place", () => {
  const orders = Array.from({ length: ORDERS }, (_, seed) => played(seed + 1));
  const [shortest] = orders
    .filter(({ wrong }) => wrong !== null)
    .toSorted((one, other) => one.did.length - other.did.length)
    .map(({ did, wrong }) => `${wrong}, after: ${did.join(", ")}`);

  expect(shortest).toBeUndefined();
  expect(new Set(orders.flatMap(({ happened }) => [...happened]))).toEqual(new Set(Object.keys(EVERY_HAPPENING)));
});
