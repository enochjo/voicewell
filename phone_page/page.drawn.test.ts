// The Phone page as an iPhone draws it, on the try page, driven by the Harness. From every Scene, or those
// scripts/shoot names, the Harness taps every control a few taps deep and draws every place, menu page and pop-up
// reached in every Stress state, filming each tap; these tests state what must hold of what it gives back.

import { describe, expect, type TestContext, test } from "vitest";
import {
  type ContactSheet,
  codeRead,
  drawingWritten,
  type Explored,
  explore,
  type Jump,
  type MotionReport,
  type StressState,
  type View,
} from "./harness/src/harness";
import type { MenuPage, Place } from "./page/src/pure_piece";

// The Scenes scripts/shoot names, one a line: each a Scene's whole name, or the start of several's followed by "*".
const {
  env: { VOICEWELL_DRAWING_SCENES: NAMED_SCENES = "" },
}: { env: { VOICEWELL_DRAWING_SCENES?: string } } = await import("node:process" as string);
const NAMED = NAMED_SCENES.split("\n").filter((name) => name !== "");

// The Stress states: at rest, then each changed one way, scrolled so the page's end is seen clear of the home bar; the
// QR code measured at rest, largest text and smallest phone; a glide caught on the smallest, which fills soonest.
const AT_REST: StressState = {
  name: "at rest",
  phone: "iPhone 15 Pro",
  toolbar: "shown",
  textSize: 17,
  figures: "usual",
  keyboard: false,
  scrolled: [],
  codeMeasured: true,
  glideCaught: false,
};
// The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge.
const LARGEST_TEXT: StressState = { ...AT_REST, name: "largest text", textSize: 23 };
const SMALLEST_PHONE: StressState = { ...AT_REST, name: "smallest phone", phone: "iPhone SE", glideCaught: true };
const STATES: readonly StressState[] = [
  {
    ...AT_REST,
    scrolled: [
      { name: "scrolled to the middle", to: "middle" },
      { name: "scrolled to the bottom", to: "bottom" },
    ],
  },
  {
    ...AT_REST,
    name: "toolbar collapsed",
    toolbar: "collapsed",
    codeMeasured: false,
    scrolled: [{ name: "toolbar collapsed, scrolled to the bottom", to: "bottom" }],
  },
  { ...AT_REST, name: "keyboard up", keyboard: true, codeMeasured: false },
  { ...SMALLEST_PHONE, name: "keyboard up, smallest phone", keyboard: true, codeMeasured: false, glideCaught: false },
  LARGEST_TEXT,
  { ...LARGEST_TEXT, name: "largest text, toolbar collapsed", toolbar: "collapsed", codeMeasured: false },
  SMALLEST_PHONE,
  {
    ...AT_REST,
    name: "largest phone, toolbar collapsed",
    phone: "iPhone 15 Pro Max",
    toolbar: "collapsed",
    codeMeasured: false,
  },
  {
    ...AT_REST,
    name: "longest figures, toolbar collapsed",
    figures: "longest",
    toolbar: "collapsed",
    codeMeasured: false,
  },
];

// Every kind of place, and every page of the menu, as the pure piece types them; exploring must reach each.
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

// What exploring and drawing gave, and the contact sheets written, found once on first ask, as it takes minutes. Its
// failure fails the first test to ask; each later one is skipped, saying so.
let drawing: Promise<{ readonly explored: Explored; readonly sheets: readonly ContactSheet[] }> | undefined;
const drawn = (skip: TestContext["skip"]) => {
  drawing ??= explore(NAMED, STATES).then(async (explored) => ({ explored, sheets: await drawingWritten(explored) }));
  return toldOnce(drawing, skip);
};
const explored = async (skip: TestContext["skip"]) => (await drawn(skip)).explored;
// Failures a test has already failed with.
const told = new WeakSet<object>();
async function toldOnce<Gives>(shared: Promise<Gives>, skip: TestContext["skip"]): Promise<Gives> {
  try {
    return await shared;
  } catch (failed) {
    if (told.has(failed as object)) {
      skip("skipped, as a test above failed on the same step");
    }
    told.add(failed as object);
    throw failed;
  }
}
const DRAWING_EVERY = 10 * 60_000;

// Skips a test in a partial Drawing, saying so, unless the Drawing draws each of `scenes`; every Scene if none named.
async function scenesNeeded(skip: TestContext["skip"], scenes?: readonly string[]): Promise<void> {
  const { partial, scenes: drawnScenes } = await explored(skip);
  skip(
    scenes === undefined ? partial : !scenes.every((scene) => drawnScenes.includes(scene)),
    `skipped in a partial Drawing, as it needs ${scenes === undefined ? "every Scene" : scenes.join(" and ")}`,
  );
}

describe("Exploring every Scene, tapping every control", () => {
  test("reaches every kind of place and every page of the menu", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    await scenesNeeded(skip);
    const { reached } = await explored(skip);
    const places = new Set<string>(reached.map(({ place }) => place));
    const menus = new Set<string>(reached.map(({ menu }) => menu));

    expect([
      ...Object.keys(PLACE_KINDS).filter((kind) => !places.has(kind)),
      ...Object.keys(MENU_PAGES).filter((kind) => !menus.has(kind)),
    ]).toEqual([]);
  });

  test("writes one contact sheet for each kind of place, its Shots and Filmstrips together", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    await scenesNeeded(skip);
    const { sheets } = await drawn(skip);

    expect(
      sheets
        .filter(({ pages }) => pages.length > 0)
        .map(({ kind }) => kind)
        .sort(),
    ).toEqual(Object.keys(PLACE_KINDS).sort());
  });
});

describe("Every place and pop-up reached, in every stress state", () => {
  // Each of what a view shows, picked by `breaches`, by the place and view drawn.
  const named = async (skip: TestContext["skip"], breaches: (view: Explored["views"][number]) => readonly string[]) =>
    (await explored(skip)).views
      .flatMap((view) => breaches(view).map((each) => `${view.place} -- ${view.view}: ${each}`))
      .sort()
      .join("\n");

  test("shows every word whole", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    expect(await named(skip, ({ cut }) => cut.map((words) => `"${words}`))).toBe("");
  });

  test("lets nothing behind the pop-up on top be reached", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    expect(await named(skip, ({ reachable }) => reachable.map((control) => `${control} can be reached`))).toBe("");
  });

  test("draws each Bubble's divider", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    expect(
      await named(skip, ({ divider }) =>
        divider !== null && divider <= DIVIDER_SHOWS ? ["a Bubble's divider isn't drawn"] : [],
      ),
    ).toBe("");
  });

  test("keeps every word and control off the notch and the home bar, and out from under the keyboard", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    expect(await named(skip, ({ covered }) => covered.map((words) => `"${words}`))).toBe("");
  });

  // Headless WebKit draws no rubber band, so this reads what Safari decides it from: the page's own scroller refusing
  // to be pulled past its ends, which moves everything fixed on it with the page.
  test("pulls nothing on the page past its top or bottom, so its fixed parts stay put", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    expect(await named(skip, ({ overscroll }) => (overscroll === "none" ? [] : [`overscrolls: ${overscroll}`]))).toBe(
      "",
    );
  });
});

describe("The Invite link's QR code, wherever a place reached shows it", () => {
  // Each of what the code shows in the stress states `states`, as each place first opens, picked by `breaches`, by the
  // place and state drawn.
  const named = async (
    skip: TestContext["skip"],
    states: readonly StressState[],
    breaches: (view: View, code: NonNullable<View["code"]>) => Promise<readonly string[]> | readonly string[],
  ) => {
    const opened = (await explored(skip)).views.filter(
      (view) => view.view === view.state && states.some(({ name }) => name === view.state),
    );
    const found = await Promise.all(
      opened.map(async (view) =>
        view.code === null
          ? []
          : (await breaches(view, view.code)).map((each) => `${view.place} -- ${view.state}: ${each}`),
      ),
    );
    return found.flat().sort();
  };

  test("reads as the Invite link, at the default and the largest text size", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const read = await named(skip, [AT_REST, LARGEST_TEXT], async (view) => {
      const text = await codeRead(view);
      return [text === INVITE_LINK ? "read" : `reads as ${text ?? "nothing"}`];
    });

    // A partial Drawing may reach no place showing the code.
    expect(read.length > 0 || (await explored(skip)).partial).toBe(true);
    expect(read.filter((each) => !each.endsWith(": read")).join("\n")).toBe("");
  });

  test("shows whole, with four modules of quiet space around it that nothing covers, as it first opens", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const covered = await named(skip, [AT_REST, LARGEST_TEXT, SMALLEST_PHONE], (_, { inQuietSpace }) => inQuietSpace);

    expect(covered.join("\n")).toBe("");
  });

  test("has Share link and Copy link shown beside it on an iPhone 15 Pro, with no scrolling", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const hidden = await named(skip, [AT_REST, LARGEST_TEXT], (_, { whollyShown }) =>
      BESIDE_THE_CODE.filter((label) => !whollyShown.includes(label)),
    );

    expect(hidden.join("\n")).toBe("");
  });
});

describe("The try page, opened on no Scene", () => {
  test("offers every Scene by name, and picking one opens it", { timeout: DRAWING_EVERY }, async ({ skip }) => {
    const { picker, scenes, reached } = await explored(skip);
    const opening = reached.find(({ name }) => name === picker.picked);

    expect(picker.offered).toEqual(expect.arrayContaining([...scenes, `${scenes[0]}, longest figures`]));
    expect(picker.opened).toBe(picker.picked);
    expect(picker.shows).toEqual(opening?.controls.map(({ name }) => name));
  });
});

// Places reached where something moves as they open: the waiting card's stripes and fill, Bubbles typing in under the
// Speaking cue, a pop-up growing, and the menu opening and closing.
const MOVING = [
  "Host at Start -- tap Start session",
  "Host, every kind of feed item",
  "Host at Start -- tap Group Family",
  "Host at Start -- tap Menu",
  "Host at Start -- tap Menu, then tap Close menu",
];
// The Scenes MOVING's places are reached from.
const MOVING_SCENES = [...new Set(MOVING.map((name) => name.split(" -- ")[0] ?? name))];

describe("Time on the try page", () => {
  // Filmstrips are left out: a Bubble typing in is pictured as the page draws it, which time stepped doesn't fix.
  test("exploring again draws the same Shots and films the same Motion reports, motion and all", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    await scenesNeeded(skip, MOVING_SCENES);
    await explored(skip);
    const again = await explore(MOVING_SCENES, []);
    const named = new Set([...again.reached, ...again.tapped].map(({ name }) => name));
    const compared = again.redrawn.filter(({ kind }) => kind === "Shot" || kind === "Motion report");

    expect(MOVING.filter((name) => !named.has(name))).toEqual([]);
    expect(compared.filter(({ same }) => !same).map(({ kind, name }) => `${kind}: ${name}`)).toEqual([]);
    expect(compared.length).toBeGreaterThan(MOVING.length);
  });
});

describe("Naming", () => {
  test("tapping a Bubble's words opens no naming card, and tapping its Voice's circle does, anywhere in a full tap's square", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    await scenesNeeded(skip, ["Host, in session"]);
    const { reached, tapped } = await explored(skip);
    const opening = reached.find(({ name }) => name === "Host, in session");
    const named = tapped.find(({ name }) => name === "Host, in session -- tap Rename Mum");

    const said = opening?.words.filter(({ words }) => words === "Did you remember to bring the charger?") ?? [];

    expect(said.length).toBeGreaterThan(0);
    expect(said.filter(({ control }) => control !== null)).toEqual([]);
    // Apple's least tap, centred on the circle and drawn larger than it, reaches it at every corner.
    expect(opening?.controls.find(({ name }) => name === "Rename Mum")?.reach).toBeGreaterThanOrEqual(TAP_MIN / 2 - 1);
    expect(named).toMatchObject({ popUps: ["Who is this?"], fields: ["Mum"] });
  });
});

describe("The menu's button", () => {
  test("dragging the menu's button to the top left corner docks it there, a margin in from the edge and the clock", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    await scenesNeeded(skip, ["Host at Start"]);
    const { docked } = await explored(skip);

    // The margin is 20, as tokens.css has it, and the iPhone 15 Pro's safe area at the top 59.
    expect(
      docked.find(
        ({ scene, control, corner }) => scene === "Host at Start" && control === "Menu" && corner === "top left",
      )?.box,
    ).toMatchObject({ x: 20, y: 79 });
  });
});

describe("The feed", () => {
  test("swiping the feed while it glides to new words stops it where the finger left it", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const scene = "Host, every kind of feed item";
    await scenesNeeded(skip, [scene]);
    const { glides } = await explored(skip);
    const glide = glides.find((each) => each.scene === scene);

    // Further from the end than the finger moved it: the glide was caught before it got there.
    expect((glide?.end ?? 0) - (glide?.lifted ?? 0)).toBeGreaterThan(glide?.swiped ?? 0);
    expect(glides.filter(({ still, lifted }) => still !== lifted)).toEqual([]);
  });
});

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
} as const;

// Each motion rule `report` breaks, by the limits.
function motionBreaches(report: MotionReport): string[] {
  const { startSnap, endSnap, overshoot, loop } = report;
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
    ...(loop === null
      ? []
      : [
          ...loop.notLayoutFree.map((animated) => `layout-free: animates ${animated}`),
          ...jumped(loop.largestJump),
          ...loop.flashes.map((what) => `flash: ${what}`),
        ].map((breach) => `one loop, ${breach}`)),
  ];
}

// #1132: typing grows a Bubble a line at a time and re-wraps half-typed words, so the feed, new, starts `px` off.
const typedInto = (px: number) => [
  "largest jump: ol.feed moves 70.36 px in frame 1, 70.36 times its neighbours",
  `start snap: ol.feed starts ${px} px off`,
  "overshoot: span.final by 47.67 px",
];
// #1133: the Front desk says ready at its first ask, so the waiting card shows for a moment, appearing at once, and
// its words and fill fade as it turns into the button; `what` of its shape starts `px` off.
const readyAtOnce = (what: string, px: number) => [
  "flash: div.waiting-bar",
  "flash: div.waiting-drift",
  "flash: div.waiting-stripes",
  "flash: p.waiting-status",
  `start snap: div.${what} starts ${px} px off`,
];
// The one list of the motion rules today's page is known to break, by film, each waiting on the issue it names.
const KNOWN_MOTION_FAILURES: Readonly<Record<string, readonly string[]>> = {
  "Guest, invited -- tap Join": typedInto(202.09),
  "Guest, session ready after waiting -- tap Join": typedInto(285.48),
  "Host, session ready -- tap Start session": typedInto(285.48),
  "Host, session ready -- tap Menu, then tap Mic": typedInto(131.45),
  "Ended, Receipt not yet kept -- tap Start another session": readyAtOnce("shape-bottom", 422.06),
  "Ended, with Receipt -- tap Start another session": readyAtOnce("shape-bottom", 214.06),
  "Ended, with Receipt -- tap Receipt, then tap Start another session": readyAtOnce("shape-top", 509.44),
  "Host, session lost -- tap Try again": readyAtOnce("shape-top", 327.59),
  "Host, session lost -- tap Menu, then tap Sign out, then tap Try again": readyAtOnce("shape-top", 327.59),
  // #1162: an open menu page swaps at once when sign-in changes under it.
  "Guest, invited -- tap Join, then tap Menu, then tap Become a Member, then tap Continue with Google": [
    "start snap: div.rows starts 156.64 px off",
  ],
  // #1163: Delete Account's confirming pop-up doesn't grow out of the button that opens it.
  "Host at Start -- tap Menu, then tap Delete Account, then tap Delete Account": [
    "start snap: div.pop-up-inner starts 241.09 px off",
  ],
  // #1164: the menu growing down from a button docked at the top judders once.
  "Host, in session, menu at the top -- tap Menu": [
    "largest jump: div.pop-up-inner moves 3.36 px in frame 24, 3.36 times its neighbours",
  ],
};

describe("Motion", () => {
  test("every Scene opening, every tap explored and every wait for the World breaks no motion rule but those known", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    // The known failures are named by the first way to each film among every Scene.
    await scenesNeeded(skip);
    const { films } = await explored(skip);

    expect(Object.fromEntries([...films].map(([film, report]) => [film, motionBreaches(report).sort()]))).toEqual(
      Object.fromEntries([...films.keys()].map((film) => [film, [...(KNOWN_MOTION_FAILURES[film] ?? [])].sort()])),
    );
  });

  test("the waiting card turning into the button as the session gets ready breaks no motion rule", {
    timeout: DRAWING_EVERY,
  }, async ({ skip }) => {
    const scene = "Host, session ready while waiting";
    await scenesNeeded(skip, [scene]);
    const report = (await explored(skip)).films.get(`${scene} -- waits`);

    expect(report).toBeDefined();
    expect(report === undefined ? [] : motionBreaches(report)).toEqual([]);
  });
});
