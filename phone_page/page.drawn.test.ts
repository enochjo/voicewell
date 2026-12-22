// The Phone page as an iPhone draws it, on the try page, driven by the Harness. Every Screen, or those scripts/test
// names, has one test, always the same: opened directly, drawn in every Stress state, each control tapped once and what
// follows filmed; the test states what must hold of what the Harness gives back.

import { describe, expect, type TestContext, test } from "vitest";
import {
  AT_REST,
  type ClosingReport,
  codeRead,
  type Drawn,
  type Jump,
  LARGEST_TEXT,
  type LaidOut,
  type MotionReport,
  SCREENS,
  type Sits,
  SMALLEST_PHONE,
  STATES,
  type StressState,
  screensDrawn,
  type UpAndDown,
} from "./harness/src/harness";

// The Screens scripts/test names, one a line, or every Screen when it names none, as on GitHub.
const {
  env: { VOICEWELL_DRAWING_SCREENS: NAMED = "" },
}: { env: { VOICEWELL_DRAWING_SCREENS?: string } } = await import("node:process" as string);
const TESTED = NAMED === "" ? SCREENS : NAMED.split("\n");

// Every phone size, its toolbar shown or collapsed, at the default and the largest text, a Screen's layout is measured on.
const PHONES = (["iPhone SE", "iPhone 15 Pro", "iPhone 15 Pro Max"] as const).flatMap((phone) =>
  (["shown", "collapsed"] as const).flatMap((toolbar) =>
    [AT_REST.textSize, LARGEST_TEXT.textSize].map(
      (textSize): StressState => ({
        ...AT_REST,
        name: `${phone}, toolbar ${toolbar}, text ${textSize}`,
        phone,
        toolbar,
        textSize,
      }),
    ),
  ),
);
// The one of them the owner's own phone was measured in.
const OWNERS_PHONE = `iPhone 15 Pro, toolbar shown, text ${AT_REST.textSize}`;
// How far in from the edges of the page what is at rest on it stands, in CSS pixels, as tokens.css has it.
const MARGIN = 20;
// The Screens drawn twice, to prove a Drawing is repeatable: where the waiting card's stripes and fill move, Bubbles type
// in under the Speaking cue, a pop-up grows, and the menu closes.
const DRAWN_TWICE = ["Host, getting a GPU", "Host, every kind of feed item", "Host at Start", "Host at Start, menu"];

// The session's Invite link, as the try page's Scenes give it.
const INVITE_LINK = `https://voicewell.test/#${new URLSearchParams({ session_address: "https://session.voicewell.test", invite: "the-invite" })}`;
// What the buttons beside the code say.
const BESIDE_THE_CODE = ["Share link", "Copy link"];

// How far, in any colour channel out of 255, a row must differ from the Bubble's surface to show as a line; the divider
// differs by about 30, and smoothing at its edges by a few.
const DIVIDER_SHOWS = 12;

// The Drawing, which starts as the first test asks for its Screen, and each drawn so far. Its failure fails the test then
// waiting; each later one is skipped, saying so.
const drawing = screensDrawn(TESTED, STATES, DRAWN_TWICE, PHONES);
const drawnSoFar = new Map<string, Drawn>();
async function drawn(name: string, skip: TestContext["skip"]): Promise<Drawn> {
  for (;;) {
    const screen = drawnSoFar.get(name);
    if (screen !== undefined) {
      return screen;
    }
    const next = await drawing.next();
    if (next.done) {
      skip("skipped, as the Drawing failed in a test above");
    } else {
      drawnSoFar.set(next.value.name, next.value);
    }
  }
}
const DRAWING_EVERY = 10 * 60_000;

// What each Screen's pop-up belongs to, and closes back into: the row, the menu's button or the first Bubble's Voice circle.
const BELONGS_TO: Readonly<Record<string, string>> = {
  "Opening, Front desk yet to answer, menu": "menu",
  "Opening, Front desk can't be reached, menu": "menu",
  "Guest opening, Front desk yet to answer, menu": "menu",
  "Guest opening, Front desk yet to answer, Invite people": "invite_people",
  "Guest opening, Front desk can't be reached, menu": "menu",
  "Signed out at Start, menu": "menu",
  "Host at Start, Groups": "group",
  "Host at Start, Create Group": "group",
  "Host at Start, My language": "place_language",
  "Host at Start, menu": "menu",
  "Host at Start, Credits": "credits",
  "Host at Start, Buy Credits": "buy_credits",
  "Host at Start, Receipts": "receipts",
  "Host at Start, Refund": "refund",
  "Host at Start, Delete Account": "delete_account",
  "Host, Front desk yet to answer, menu": "menu",
  "Host, Front desk yet to answer, signed out, menu": "menu",
  "Host, getting a GPU, menu": "menu",
  "Host, joining the session, menu": "menu",
  "Host, joining the session, Invite people": "invite_people",
  "Host, joining the session, End session": "end_session",
  "Host, joining the session, signed out, menu": "menu",
  "Host, joining the session, signed out, End session": "end_session",
  "Host, session ready, menu": "menu",
  "Host, session ready, My language": "my_language",
  "Host, in session, menu": "menu",
  "Host, in session, naming a Voice": "circle 1",
  "Host, in session, menu at the top, open": "menu",
  "Host, session lost, menu": "menu",
  "Host, session lost, signed out, menu": "menu",
  "Ended, with Receipt, menu": "menu",
  "Guest, invited, menu": "menu",
  "Guest, invited, My language": "place_language",
  "Guest, getting a GPU, menu": "menu",
  "Guest, getting a GPU, Invite people": "invite_people",
  "Guest, session ready after waiting, menu": "menu",
  "Guest, in session, menu": "menu",
  "Guest, in session, My language": "my_language",
  "Guest, in session, Become a Member": "become_member",
  "Guest, in session, signed in, Become a Member": "become_member",
  "Guest, in session, naming a Voice": "circle 1",
  "Ended, as a Guest, menu": "menu",
};

// What `screen` breaks of all that must hold of every Screen but its motion, each naming where.
async function breaches(screen: Drawn): Promise<string[]> {
  const { name, broke, landings, views, glides, docked, closedInto, redrawn } = screen;
  const lost = landings
    .filter(({ on }) => on.length === 0)
    .map(
      ({ gesture, told }) =>
        `${name}, then ${gesture}: lands on a Screen not on the list, which scenes.ts must gain a Scene for: ${told}`,
    );
  const seen = views.flatMap((view) =>
    [
      ...view.cut.map((words) => `"${words}`),
      ...view.reachable.map((control) => `${control} can be reached behind the pop-up on top`),
      ...(view.divider !== null && view.divider <= DIVIDER_SHOWS ? ["a Bubble's divider isn't drawn"] : []),
      ...(view.mic.ringed && !view.mic.marked ? ["the green ring says the mic is on by its colour alone"] : []),
      ...(view.mic.marked && !view.mic.ringed ? ["the mic mark shows without its green ring"] : []),
      // Headless WebKit draws no rubber band, so this reads what Safari decides it from: the page's own scroller refusing
      // to be pulled past its ends, which moves everything fixed on it with the page.
      ...(view.overscroll === "none" ? [] : [`is pulled past its top or bottom: ${view.overscroll}`]),
    ].map((breach) => `${name} -- ${view.view}: ${breach}`),
  );
  const codes = await Promise.all(
    views
      .filter(({ view, state }) => view === state)
      .map(async (view) => (await codeBreaches(view)).map((breach) => `${name} -- ${view.state}: ${breach}`)),
  );
  const into = BELONGS_TO[name] ?? null;
  return [
    ...broke,
    ...lost,
    ...seen,
    ...codes.flat(),
    ...(closedInto === into ? [] : [`${name}: its pop-up closes into ${closedInto}, not ${into}`]),
    // On the owner's iPhone the page starts 59 down the screen and a pop-up 123: below the page's own room for the clock,
    // 44, and the margin, 20, as tokens.css has them.
    ...(docked === null || (docked.x === MARGIN && docked.y === 64)
      ? []
      : [
          `${name}: its menu's button, dragged to the top left corner, docks at ${docked.x}, ${docked.y}, not ${MARGIN}, 64`,
        ]),
    ...glides
      .filter(({ still, lifted }) => still !== lifted)
      .map(({ still, lifted }) => `${name}: caught gliding at ${lifted}, the feed stops at ${still}`),
    // Filmstrips are left out: a Bubble typing in is pictured as the page draws it, which time stepped doesn't fix.
    ...redrawn
      .filter(({ kind, same }) => (kind === "Shot" || kind === "Motion report") && !same)
      .map((file) => `drawn twice, comes out otherwise: ${file.kind}, ${file.name}`),
  ].sort();
}

// What a Screen's layout breaks, as `laid` measures it on one phone.
function layoutBreaches(laid: LaidOut): string[] {
  const { session, codeOffCentre, noteOffCentre, colourScheme, sits } = laid;
  const { name, state, hidden, rows, cutAtTheEnd, moreShown, outOfTheCard } = laid;
  return [
    ...hidden,
    ...rowBreaches(rows),
    ...session.flatMap(({ times, read, controls, long, newestAbove, foot, outOfView, moved }) => {
      const when = `moved ${times} times, Safari's controls ${controls}`;
      return [
        ...outOfView.map((words) => `the foot's "${words}" isn't wholly in view, ${when}`),
        ...(read === "at its end" && foot.length > 0 && newestAbove < 0
          ? [`the foot covers ${(-newestAbove).toFixed(1)} px of the newest words, ${when}`]
          : []),
        // A short session ends higher.
        ...(read === "at its end" &&
        foot.length === 0 &&
        (long ? Math.abs(newestAbove - MARGIN) : MARGIN - newestAbove) > 1
          ? [`the newest words rest ${newestAbove.toFixed(1)} px up, not ${MARGIN}, ${when}`]
          : []),
        ...(read === "scrolled up" && moved > 1
          ? [`a reader scrolled up is moved ${moved.toFixed(1)} px, ${when}`]
          : []),
      ];
    }),
    ...cutAtTheEnd.map((words) => `the pop-up's end cuts ${words}`),
    ...(moreShown === false ? ["nothing shows that the pop-up scrolls"] : []),
    ...outOfTheCard.map((what) => `${what} runs out of the waiting card`),
    ...((codeOffCentre ?? 0) > 1 ? [`the QR code is ${codeOffCentre?.toFixed(1)} px off its card's middle`] : []),
    ...((noteOffCentre ?? 0) > 1
      ? [`a note is ${noteOffCentre?.toFixed(1)} px off the middle of the Bubbles' column`]
      : []),
    ...cutBreaches(sits),
    ...(/dark/.test(colourScheme) || !/light/.test(colourScheme) ? [`its colours are ${colourScheme}`] : []),
  ].map((fault) => `${name} -- ${state}: ${fault}`);
}

// Whether words in rows line up, whichever card their row is in (DESIGN_STANDARDS.md, "One grid per screen").
function rowBreaches([first, ...others]: LaidOut["rows"]): string[] {
  const off = first === undefined ? [] : others.filter(({ left }) => Math.abs(left - first.left) > ROUNDING);
  return off.length === 0
    ? []
    : [`rows start off the line of "${first?.words}": ${off.map(({ words }) => `"${words}"`).join(", ")}`];
}

// How far, in CSS pixels, something may seem to cross a line only because the page's sizes are fractions.
const ROUNDING = 0.1;

// What ends in a visible cut on the phone. Safari lets what scrolls with the page show on under its controls, but cuts off
// whatever is pinned to the screen, its shadow too, where they start, which is where the page starts and ends (ADR 0190).
function cutBreaches({ page, pinned, boxes, stopsShort }: Sits): string[] {
  const crossed = (what: string, { top, bottom }: UpAndDown) => [
    ...(bottom > page.bottom + ROUNDING
      ? [`${what} is cut off, reaching ${(bottom - page.bottom).toFixed(1)} px under Safari's controls`]
      : []),
    ...(top < page.top - ROUNDING
      ? [`${what} is cut off, reaching ${(page.top - top).toFixed(1)} px above the page`]
      : []),
  ];
  return [
    ...pinned.flatMap(({ what, shadow, ...itself }) => [
      ...crossed(what, itself),
      ...(shadow === null ? [] : crossed(`the shadow of ${what}`, shadow)),
    ]),
    ...boxes.map(
      ({ what, top, bottom }) =>
        `the place scrolls inside ${what}, so it stops at ${top.toFixed(1)} and ${bottom.toFixed(1)} on the screen; scrolling with the page, it would show from edge to edge`,
    ),
    ...(["top", "bottom"] as const)
      .filter((end) => (stopsShort[end] ?? 0) > 0)
      .map((end) => `the place, scrolled partway, stops ${stopsShort[end]} px short of the page's ${end}`),
  ];
}

// What the Invite link's QR code breaks as a Screen opens in the Stress state of `view`, where it is measured.
async function codeBreaches(view: Drawn["views"][number]): Promise<string[]> {
  if (view.code === null) {
    return [];
  }
  const { inQuietSpace, whollyShown } = view.code;
  const beside = view.state === SMALLEST_PHONE.name ? [] : BESIDE_THE_CODE;
  const read = view.state === SMALLEST_PHONE.name ? INVITE_LINK : await codeRead(view);
  return [
    ...(read === INVITE_LINK ? [] : [`the QR code reads as ${read ?? "nothing"}`]),
    ...inQuietSpace.map((what) => `the QR code's four modules of quiet space: ${what}`),
    ...beside.filter((label) => !whollyShown.includes(label)).map((label) => `${label} isn't shown beside the QR code`),
  ];
}

// The Motion report's starting limits, each guessed, to be tightened once real numbers are seen.
const MOTION_LIMITS = {
  // How many times further than the frames on either side of it one frame may move something.
  jump: 3,
  // How far, in CSS pixels, motion's first frame may be from the page before the gesture, and its last from the page
  // settled after it.
  startSnap: 1,
  endSnap: 1,
  // How far, in CSS pixels, what isn't declared springy may go past where it ends.
  overshoot: 1,
  // Of a pop-up closing: how much of what is under it may show through, and how much around it it may cover, of 100.
  seenThrough: 5,
  spilled: 5,
  // How far, of 255, its strongest mark must stand from its own colour.
  contrast: 48,
  // How much of what it shrinks into may change as it goes, of 100.
  poppedIn: 1,
} as const;

// Each motion rule a pop-up closing as `closing` says breaks, each with what to do.
function closingBreaches({ overshoot, seenThrough, spilled, faintest, poppedIn }: ClosingReport): string[] {
  return [
    ...(overshoot > MOTION_LIMITS.overshoot
      ? [`closing overshoots: goes ${overshoot} px past its end; close on an easing that never passes it`]
      : []),
    ...(seenThrough.percent > MOTION_LIMITS.seenThrough
      ? [`closing fades: ${seenThrough.percent}% of what is under shows in frame ${seenThrough.frame}; keep it solid`]
      : []),
    ...(spilled.percent > MOTION_LIMITS.spilled
      ? [`closing spills: covers ${spilled.percent}% of what is around it in frame ${spilled.frame}`]
      : []),
    ...(faintest.contrast < MOTION_LIMITS.contrast
      ? [`closing goes blank: nothing shows on it in frame ${faintest.frame}; show what it shrinks into by then`]
      : []),
    ...(poppedIn > MOTION_LIMITS.poppedIn
      ? [`closing pops: ${poppedIn}% of what it shrinks into changes as it goes; show that before it arrives`]
      : []),
  ];
}

// Each motion rule `report` breaks, by the MOTION_LIMITS.
function motionBreaches(report: MotionReport): string[] {
  const { startSnap, endSnap, overshoot, loop, closing } = report;
  const jumped = (jump: Jump) =>
    jump.times > MOTION_LIMITS.jump
      ? [`largest jump: ${jump.what} moves ${jump.px} px in frame ${jump.frame}, ${jump.times} times its neighbours`]
      : [];
  return [
    ...report.outsideTheModule.map((animated) => `outside the motion module: animates ${animated}`),
    ...report.notLayoutFree.map((animated) => `layout-free: animates ${animated}`),
    ...jumped(report.largestJump),
    ...(startSnap.px > MOTION_LIMITS.startSnap ? [`start snap: ${startSnap.what} starts ${startSnap.px} px off`] : []),
    ...(endSnap.px > MOTION_LIMITS.endSnap ? [`end snap: ${endSnap.what} ends ${endSnap.px} px off`] : []),
    ...report.flashes.map((what) => `flash: ${what}`),
    ...(overshoot.px > MOTION_LIMITS.overshoot ? [`overshoot: ${overshoot.what} by ${overshoot.px} px`] : []),
    ...(closing === null ? [] : closingBreaches(closing)),
    ...(loop === null
      ? []
      : [
          ...loop.notLayoutFree.map((animated) => `layout-free: animates ${animated}`),
          ...jumped(loop.largestJump),
          ...loop.flashes.map((what) => `flash: ${what}`),
        ].map((breach) => `one loop, ${breach}`)),
  ];
}

describe("Every Screen", () => {
  test.for(TESTED)("%s", { timeout: DRAWING_EVERY }, async (name, { skip }) => {
    const screen = await drawn(name, skip);
    const motion = [...screen.films].flatMap(([film, report]) =>
      motionBreaches(report).map((broken) => `${film}: ${broken}`),
    );

    // Each phone, with the usual and the longest figures.
    for (const { name } of PHONES) {
      expect(screen.laidOut.filter(({ state }) => state === name)).toHaveLength(2);
    }
    expect([...(await breaches(screen)), ...screen.laidOut.flatMap(layoutBreaches)]).toEqual([]);
    expect(motion).toEqual([]);
  });
});

// What must hold of one Screen alone, tested when that Screen is.
const testOf = (screen: string, name: string, holds: (drawn: Drawn) => void) =>
  test.runIf(TESTED.includes(screen))(name, { timeout: DRAWING_EVERY }, async ({ skip }) =>
    holds(await drawn(screen, skip)),
  );

describe("The simulated iPhone", () => {
  // Measured on the owner's iPhone 14 Pro, the same screen size (ADR 0190). Where the pop-up starts depends on its words.
  testOf(
    "Host at Start, Receipts",
    "has the page, and its pop-up's end, where the owner's iPhone does",
    ({ laidOut }) => {
      const sits = laidOut.find(
        ({ name, state }) => name === "Host at Start, Receipts" && state === OWNERS_PHONE,
      )?.sits;

      expect(sits?.page).toEqual({ top: 59, bottom: 754 });
      expect(sits?.popUp?.bottom).toBeCloseTo(734, 0);
    },
  );
});

describe("The menu's button", () => {
  const said = ({ views }: Drawn) => new Set(views.map(({ mic: { ringed, marked } }) => `${ringed}, ${marked}`));
  for (const screen of ["Host, in session", "Host, in session, menu", "Guest, in session"]) {
    testOf(screen, `shows its green ring and its mic mark while the mic is on, ${screen}`, (drawn) => {
      expect(said(drawn)).toEqual(new Set(["true, true"]));
    });
  }
  testOf("Host at Start", "shows neither its green ring nor its mic mark while the mic is off", (drawn) => {
    expect(said(drawn)).toEqual(new Set(["false, false"]));
  });
});

describe("The Invite link's QR code", () => {
  testOf("Host, getting a GPU", "shows on the waiting card", ({ views }) => {
    expect(views.find(({ view }) => view === AT_REST.name)?.code).not.toBeNull();
  });
});

describe("The feed", () => {
  testOf("Host, in session", "shows words that arrive after the page has stood still", ({ landings }) => {
    const words = landings.find(({ gesture }) => gesture === "waits")?.shown.words;

    expect(words).toContain("Yes, it's in the blue bag by the door. Did you remember to b");
  });
});

describe("The session's foot", () => {
  testOf(
    "Host, losing the session",
    "says the connection was lost, then why the session was and offers Try again, wherever the feed is scrolled",
    ({ laidOut }) => {
      const said = laidOut
        .flatMap(({ session }) => session)
        .filter(({ controls }) => controls === "as opened")
        .map(({ times, read, foot }) => ({ times, read, foot }));

      expect(new Set(said.map(({ read }) => read))).toEqual(new Set(["at its end", "scrolled up"]));
      for (const { times, foot } of said) {
        expect(foot).toEqual(
          [[], ["Connection lost. Reconnecting."], ["The session didn't let this phone back in.", "Try again"]][times],
        );
      }
      expect(said.filter(({ times }) => times === 2)).toHaveLength(said.length / 3);
    },
  );
});
