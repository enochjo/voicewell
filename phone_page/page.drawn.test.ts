// The Phone page as an iPhone draws it, on the try page, driven by the Harness. Every Screen, or those scripts/shoot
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
  pickerTried,
  SCREENS,
  type ScreenTested,
  SMALLEST_PHONE,
  STATES,
  type StressState,
  screensDrawn,
  screensNamed,
} from "./harness/src/harness";
import type { MenuPage, Place } from "./page/src/pure_piece";

// The Screens scripts/shoot names, one a line: each a Screen's whole name, or the start of several's followed by "*".
const {
  env: { VOICEWELL_DRAWING_SCREENS: NAMED = "" },
}: { env: { VOICEWELL_DRAWING_SCREENS?: string } } = await import("node:process" as string);
const TESTED = screensNamed(NAMED.split("\n").filter((name) => name !== ""));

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
// The Screens drawn twice, to prove a Drawing is repeatable: where the waiting card's stripes and fill move, Bubbles type
// in under the Speaking cue, a pop-up grows, and the menu closes.
const DRAWN_TWICE = ["Host, getting a GPU", "Host, every kind of feed item", "Host at Start", "Host at Start, menu"];

// Every kind of place, and every page of the menu, as the pure piece types them.
const PLACE_KINDS = {
  start: true,
  starting: true,
  starting_up: true,
  joining: true,
  in_session: true,
  session_lost: true,
  session_ended: true,
} as const satisfies Record<Place["kind"], true>;
const MENU_PAGES = {
  my_language: true,
  invite_people: true,
  become_member: true,
  end_session: true,
  credits: true,
  buy_credits: true,
  receipts: true,
  refund: true,
  delete_account: true,
} as const satisfies Record<MenuPage, true>;

// The session's Invite link, as the try page's Scenes give it.
const INVITE_LINK = `https://voicewell.test/#${new URLSearchParams({ session_address: "https://session.voicewell.test", invite: "the-invite" })}`;
// What the buttons beside the code say.
const BESIDE_THE_CODE = ["Share link", "Copy link"];

// How far, in any colour channel out of 255, a row must differ from the Bubble's surface to show as a line; the divider
// differs by about 30, and smoothing at its edges by a few.
const DIVIDER_SHOWS = 12;
// The least a control can be to tap, in CSS pixels: Apple's 44pt.
const TAP_MIN = 44;

// The Drawing, made once on first ask, as it takes a while. Its failure fails the first test to ask; each later one is
// skipped, saying so.
let drawing: Promise<Drawn> | undefined;
let told = false;
async function drawn(skip: TestContext["skip"]): Promise<Drawn> {
  drawing ??= screensDrawn(TESTED, STATES, DRAWN_TWICE, PHONES);
  try {
    return await drawing;
  } catch (failed) {
    if (told) {
      skip("skipped, as a test above failed on the same step");
    }
    told = true;
    throw failed;
  }
}
const DRAWING_EVERY = 10 * 60_000;
async function tested(name: string, skip: TestContext["skip"]): Promise<ScreenTested> {
  const screen = (await drawn(skip)).screens.get(name);
  if (screen === undefined) {
    throw new Error(`${name} is tested`);
  }
  return screen;
}

// What each Screen's pop-up belongs to, and closes back into: the row, the menu's button or the first Bubble's Voice circle.
const BELONGS_TO: Readonly<Record<string, string>> = {
  "Opening, Front desk yet to answer, menu": "menu",
  "Opening, Front desk can't be reached, menu": "menu",
  "Guest opening, Front desk yet to answer, menu": "menu",
  "Guest opening, Front desk yet to answer, Invite people": "invite_people",
  "Guest opening, Front desk can't be reached, menu": "menu",
  "Signed out at Start, menu": "menu",
  "Host at Start, Groups": "group",
  "Host at Start, New Group": "group",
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
async function breaches(screen: ScreenTested): Promise<string[]> {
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
      ...view.covered.map((words) => `"${words}`),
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
    // The margin is 20, as tokens.css has it, and the iPhone 15 Pro's safe area at the top 59.
    ...(docked === null || (docked.x === 20 && docked.y === 79)
      ? []
      : [`${name}: its menu's button, dragged to the top left corner, docks at ${docked.x}, ${docked.y}, not 20, 79`]),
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
  const { name, state, underTheMenu, behindTheFoot, cutAtTheEnd, moreShown, outOfTheCard } = laid;
  const { codeOffCentre, colourScheme } = laid;
  return [
    ...underTheMenu.map((what) => `the menu's button or its strip hides ${what}`),
    ...behindTheFoot.map((words) => `the session's foot covers ${words}`),
    ...cutAtTheEnd.map((words) => `the pop-up's end cuts ${words}`),
    ...(moreShown === false ? ["nothing shows that the pop-up scrolls"] : []),
    ...outOfTheCard.map((what) => `${what} runs out of the waiting card`),
    ...((codeOffCentre ?? 0) > 1 ? [`the QR code is ${codeOffCentre?.toFixed(1)} px off its card's middle`] : []),
    ...(/dark/.test(colourScheme) || !/light/.test(colourScheme) ? [`its colours are ${colourScheme}`] : []),
  ].map((fault) => `${name} -- ${state}: ${fault}`);
}

// What the Invite link's QR code breaks as a Screen opens in the Stress state of `view`, where it is measured.
async function codeBreaches(view: ScreenTested["views"][number]): Promise<string[]> {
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

// Accepted (#1132): a Bubble starts a line tall and grows as its words type in, re-wrapping one half typed, rather than
// taking its final size at once, so the feed, new, starts `px` off.
const typedInto = (px: number) => [
  "largest jump: ol.feed moves 70.36 px in frame 1, 70.36 times its neighbours",
  `start snap: ol.feed starts ${px} px off`,
  "overshoot: span.final by 47.67 px",
];
// The same typing, in a Bubble arriving later: the feed grows by its first line at once, `px` in all.
const typedLater = (px: number) => [
  "largest jump: ol.feed moves 23.45 px in frame 1, 23.45 times its neighbours",
  `start snap: ol.feed starts ${px} px off`,
];
// Accepted (#1133): the Front desk says ready at its first ask, so the waiting card shows for a moment, appearing at
// once, and its words and fill fade as it turns into the button; `what` of its shape starts `px` off.
const readyAtOnce = (what: string, px: number) => [
  "flash: div.waiting-bar",
  "flash: div.waiting-drift",
  "flash: div.waiting-stripes",
  "flash: p.waiting-status",
  `start snap: div.${what} starts ${px} px off`,
];
// What the owner has accepted, by film, for the reasons above; any other number fails, so a new jump is still caught.
const ACCEPTED: Readonly<Record<string, readonly string[]>> = {
  "Guest, invited -- tap Join": typedInto(202.09),
  "Guest, session ready after waiting -- tap Join": typedInto(249.48),
  "Host, session ready -- tap Start session": typedInto(249.48),
  "Host, session ready, menu -- tap Mic": typedInto(156.41),
  "Ended, Receipt not yet kept -- tap Start another session": readyAtOnce("shape-bottom", 398.06),
  "Ended, with Receipt -- tap Start another session": readyAtOnce("shape-top", 241.44),
  "Ended, with Receipt unfolded -- tap Start another session": readyAtOnce("shape-top", 477.44),
  "Host, session lost -- tap Try again": readyAtOnce("shape-top", 477.25),
  "Host, session lost, signed out -- tap Try again": readyAtOnce("shape-top", 477.25),
  "Host, in session -- waits": typedLater(103.61),
  "Host, in session, menu -- waits": typedLater(103.61),
  "Host, in session, naming a Voice -- waits": typedLater(103.61),
  "Host, in session, menu at the top -- waits": typedLater(103.61),
  "Host, in session, menu at the top, open -- waits": typedLater(103.61),
  "Host, nothing said yet -- waits": typedLater(19.3),
  // The feed fills the screen, so the page, `div`, glides down as the Bubble's first line lengthens it.
  "Host, every kind of feed item -- waits": [
    "largest jump: div moves 22.45 px in frame 1, 11.23 times its neighbours",
    "start snap: ol.feed starts 103.61 px off",
  ],
  "Guest, in session -- waits": typedLater(103.61),
  "Guest, in session, menu -- waits": typedLater(103.61),
  "Guest, in session, My language -- waits": typedLater(103.61),
  "Guest, in session, Become a Member -- waits": typedLater(103.61),
  "Guest, in session, signed in, Become a Member -- waits": typedLater(103.61),
  "Guest, in session, naming a Voice -- waits": typedLater(103.61),
};
// The motion rules today's page is known to break until the issue each names is fixed, by film.
const KNOWN_FAILURES: Readonly<Record<string, readonly string[]>> = {
  // #1162: an open menu page swaps at once when sign-in changes under it.
  "Guest, in session, Become a Member -- tap Continue with Google": ["start snap: div.rows starts 156.63 px off"],
  // #1163: Delete Account's confirming pop-up doesn't grow out of the button that opens it.
  "Host at Start, Delete Account -- tap Delete Account": ["start snap: div.pop-up-inner starts 241.09 px off"],
  // #1164: the menu growing down from a button docked at the top judders once.
  "Host, in session, menu at the top -- tap Menu": [
    "largest jump: div.pop-up-inner moves 3.36 px in frame 24, 3.36 times its neighbours",
  ],
};
describe("Every Screen", () => {
  test.for(TESTED)("%s", { timeout: DRAWING_EVERY }, async (name, { skip }) => {
    const screen = await tested(name, skip);
    const allowed = Object.entries({ ...ACCEPTED, ...KNOWN_FAILURES }).filter(([film]) =>
      film.startsWith(`${name} -- `),
    );
    const motion = [...screen.films].map(([film, report]) => [film, motionBreaches(report)] as const);
    const sorted = (films: readonly (readonly [string, readonly string[]])[]) =>
      Object.fromEntries(films.map(([film, broken]) => [film, [...broken].sort()]));

    const laid = (await drawn(skip)).laidOut.get(name) ?? [];

    expect(laid).toHaveLength(2 * PHONES.length);
    expect([...(await breaches(screen)), ...laid.flatMap(layoutBreaches)]).toEqual([]);
    // A film allowed to break a rule that no longer does fails too, so the lists stay true.
    expect(sorted(motion.filter(([, broken]) => broken.length > 0))).toEqual(sorted(allowed));
  });
});

describe("The list of Screens", () => {
  test("holds every kind of place and every page of the menu", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    const listed = [...(await drawn(skip)).listed.values()];

    expect(listed.map(({ place }) => place)).toEqual(expect.arrayContaining(Object.keys(PLACE_KINDS)));
    expect(listed.map(({ popUp }) => popUp)).toEqual(expect.arrayContaining(Object.keys(MENU_PAGES)));
  });
});

describe("The contact sheets", () => {
  test("gather each kind of place tested in one of its own", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    const { screens, sheets } = await drawn(skip);
    const kinds = sheets.filter(({ pages }) => pages.length > 0).map(({ kind }) => kind);

    expect(kinds).toEqual([...new Set(kinds)]);
    expect(kinds).toEqual(expect.arrayContaining([...screens.values()].map(({ shown }) => shown.place)));
  });
});

describe("The try page, opened on no Scene", () => {
  test("offers every Screen by name, and picking one opens it, as its address does", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const picked = "Host at Start";
    const { listed } = await drawn(skip);
    const { offered, opened, shown, addressedAlike } = await pickerTried(picked);

    expect(offered).toEqual(expect.arrayContaining([...SCREENS, `${picked}, longest figures`]));
    expect(opened).toBe(picked);
    expect(shown).toEqual(listed.get(picked));
    expect(addressedAlike).toBe(true);
  });
});

// What must hold of one Screen alone, tested when that Screen is.
const testOf = (screen: string, name: string, holds: (tested: ScreenTested) => void) =>
  test.runIf(TESTED.includes(screen))(name, { timeout: DRAWING_EVERY }, async ({ skip }) =>
    holds(await tested(screen, skip)),
  );

describe("Naming", () => {
  testOf(
    "Host, in session",
    "tapping a Bubble's words opens no naming card, and tapping its Voice's circle does, anywhere in a full tap's square",
    ({ shown, landings }) => {
      const said = shown.words.filter(({ words }) => words === "Did you remember to bring the charger?");

      expect(said.length).toBeGreaterThan(0);
      expect(said.filter(({ control }) => control !== null)).toEqual([]);
      // Apple's least tap, centred on the circle and drawn larger than it, reaches it at every corner.
      expect(shown.controls.find(({ name }) => name === "Rename Mum")?.reach).toBeGreaterThanOrEqual(TAP_MIN / 2 - 1);
      expect(landings.find(({ gesture }) => gesture === "tap Rename Mum")?.shown).toMatchObject({
        popUps: ["Who is this?"],
        fields: ["Mum"],
      });
    },
  );
});

describe("The menu's button", () => {
  testOf("Host at Start", "can be dragged", ({ docked }) => {
    expect(docked).not.toBeNull();
  });
});

describe("The Invite link's QR code", () => {
  testOf("Host, getting a GPU", "shows on the waiting card", ({ views }) => {
    expect(views.find(({ view }) => view === AT_REST.name)?.code).not.toBeNull();
  });
});

describe("The feed", () => {
  testOf(
    "Host, every kind of feed item",
    "swiped while it glides to new words, is caught before it gets there",
    ({ glides: [glide] }) => {
      // Further from the end than the finger moved it.
      expect((glide?.end ?? 0) - (glide?.lifted ?? 0)).toBeGreaterThan(glide?.swiped ?? 0);
    },
  );

  testOf("Host, in session", "shows words that arrive after the page has stood still", ({ landings }) => {
    const words = landings.find(({ gesture }) => gesture === "waits")?.shown.words.map((run) => run.words);

    expect(words).toContain("Yes, it's in the blue bag by the door. Did you remember to b");
  });
});

describe("The waiting card", () => {
  testOf(
    "Host, session ready while waiting",
    "turns into the button as the session gets ready, filmed",
    ({ films, landings }) => {
      expect(films.has("Host, session ready while waiting -- waits")).toBe(true);
      expect(landings.find(({ gesture }) => gesture === "waits")?.on).toContain("Host, session ready");
    },
  );
});
