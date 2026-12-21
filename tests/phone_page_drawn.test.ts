// The Phone page as an iPhone draws it, on the try page. From every Scene it taps every control, a few taps deep, and
// draws every place, menu page and pop-up reached in every stress state, failing where a drawing breaks a rule; each
// tap is filmed into a Filmstrip and a Motion report. All of it is pictured into phone_page/shots, with a contact
// sheet for each kind of place.

import type jsQR from "jsqr";
import { type BrowserContext, devices, type Locator, type Page, webkit } from "playwright";
import { build } from "vite";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import type { MenuPage, Place } from "../phone_page/src/pure_piece";
import type { Eases, FOR_GOOD, TryPage } from "../phone_page/src/try";

// What the pure piece says the page shows, as the try page tells it.
type Showing = NonNullable<ReturnType<TryPage["showing"]>>;

// Node's own file writing, which the types this file is checked with, the page's, don't describe.
const {
  writeFile,
  readdir,
  rm,
  mkdir,
}: {
  writeFile(path: string, data: string | Uint8Array): Promise<void>;
  readdir(path: string): Promise<string[]>;
  rm(path: string, options: { recursive: true; force: true }): Promise<void>;
  mkdir(path: string, options: { recursive: true }): Promise<string | undefined>;
} = await import("node:fs/promises" as string);

const PAGE = "https://voicewell.test";
// Where the pictures go, and where the try page is built to and served from; this file runs from the repository's root.
const SHOTS = "phone_page/shots";
// Where each kind of place's contact sheet goes.
const SHEETS = `${SHOTS}/contact sheets`;
const TRY_FILES = "phone_page/try_dist";
// The QR code reader a picture of the code is read with, in the page, as a script that names itself jsQR.
const QR_READER = "node_modules/jsqr/dist/jsQR.js";

// The name of no Scene, which opens the try page on its Scene picker.
const NO_SCENE = "";
// The try page's address opened on the Scene `scene`.
const tryPage = (scene: string) => `${PAGE}/try.html?${new URLSearchParams({ scene })}`;

// The figures a view's Scene shows, as far as the test taps or looks for them: the ones a session usually has, or the
// longest a real one does, and what the names of Scenes showing them end in.
interface Figures {
  readonly sceneEnding: string;
  readonly group: string;
  readonly voice: string;
  readonly firstSaid: string;
}
const USUAL: Figures = {
  sceneEnding: "",
  group: "Family",
  voice: "Mum",
  firstSaid: "Did you remember to bring the charger?",
};
const LONGEST: Figures = {
  sceneEnding: ", longest figures",
  group: "Thursday evening Korean conversation club",
  voice: "Maximilian Alexander-Featherstonehaugh",
  firstSaid:
    "i just love how responsive things are but i don't know whether it will hold up once everybody in the room starts talking over each other",
};

/** A box on the page, in CSS pixels from its top left. */
interface Box {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

// An iPhone as the page meets it, upright in Safari with the page running under the clock (viewport-fit=cover), in
// CSS pixels from the screen's top left: its screen's width and height, its safe areas, how much of the screen the page has
// with Safari's toolbar shown (collapsed, it has all of it), how much the keyboard takes, and its notch and home bar.
interface Phone {
  readonly device: keyof typeof devices;
  readonly width: number;
  readonly height: number;
  readonly safeTop: number;
  readonly safeBottom: number;
  readonly toolbarShown: number;
  readonly keyboard: number;
  readonly notch: Box | null;
  readonly homeBar: Box | null;
}
// Safe areas: UIKit's. Toolbar shown: Playwright's Safari-measured viewport plus the status bar. Keyboard: UIKit's
// with suggestions plus Safari's AutoFill bar, 50, from the owner's iPhone 15 Pro (386). Island and home bar: Apple's.
const STANDARD_PHONE: Phone = {
  device: "iPhone 15 Pro",
  width: 393,
  height: 852,
  safeTop: 59,
  safeBottom: 34,
  toolbarShown: 659 + 59,
  keyboard: 386,
  notch: { x: (393 - 126) / 2, y: 11, width: 126, height: 37 },
  homeBar: { x: (393 - 134) / 2, y: 852 - 13, width: 134, height: 5 },
};
const LARGEST_PHONE: Phone = {
  device: "iPhone 15 Pro Max",
  width: 430,
  height: 932,
  safeTop: 59,
  safeBottom: 34,
  toolbarShown: 739 + 59,
  keyboard: 346 + 50,
  notch: { x: (430 - 126) / 2, y: 11, width: 126, height: 37 },
  homeBar: { x: (430 - 134) / 2, y: 932 - 13, width: 134, height: 5 },
};
// No notch or home bar, and a 20-pixel status bar. Its toolbar, two 44-pixel bars, is an estimate (ADR 0190), as
// Playwright's iPhone SE is the whole screen.
const SMALLEST_PHONE: Phone = {
  device: "iPhone SE",
  width: 320,
  height: 568,
  safeTop: 20,
  safeBottom: 0,
  toolbarShown: 568 - 2 * 44,
  keyboard: 253 + 50,
  notch: null,
  homeBar: null,
};

// One way a place is drawn: on which phone, with Safari's toolbar shown or collapsed, at which text size, with the
// keyboard up or not, with which figures.
interface State {
  readonly name: string;
  readonly phone: Phone;
  readonly toolbar: "shown" | "collapsed";
  // The body size the phone's text-size setting gives, in CSS pixels; iPhone's default is 17.
  readonly textSize: number;
  readonly figures: Figures;
  readonly keyboard: boolean;
  // The pixels it is pictured in: the phone's own, or one to a CSS pixel, as Filmstrips are, which draws faster.
  readonly pixels: "phone" | "css";
}
const AT_REST: State = {
  name: "at rest",
  phone: STANDARD_PHONE,
  toolbar: "shown",
  textSize: 17,
  figures: USUAL,
  keyboard: false,
  pixels: "phone",
};
// How gestures are filmed: at rest, pictured a CSS pixel to a pixel.
const FILMED: State = { ...AT_REST, name: "filmed", pixels: "css" };
// The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge.
const LARGEST_TEXT = 23;
// How many moves a finger's swipe or drag is made of, so a drag of the menu's button moves far enough to count as one.
const FINGER_MOVES = 10;
// The least a control can be to tap, in CSS pixels: Apple's 44pt.
const TAP_MIN = 44;

// How many taps deep exploring goes from each Scene's opening.
const DEPTH = 4;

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

// The session's Invite link, as the page at PAGE shows it.
const INVITE_LINK = `${PAGE}/#${new URLSearchParams({ session_address: "https://session.voicewell.test", invite: "the-invite" })}`;
const tap = (page: Page, name: string) => finger.tap(page, page.getByRole("button", { name, exact: true }).first());

let browser: Awaited<ReturnType<typeof webkit.launch>>;

beforeAll(async () => {
  await rm(SHOTS, { recursive: true, force: true });
  await mkdir(SHEETS, { recursive: true });
  await build({ configFile: "vite.try.config.ts", logLevel: "error" });
  browser = await webkit.launch();
}, 120_000);

afterAll(async () => {
  await browser?.close();
});

// How far, in any colour channel out of 255, a row must differ from the Bubble's surface to show as a line; the divider
// differs by about 30, and smoothing at its edges by a few.
const DIVIDER_SHOWS = 12;

// Pages open at once: half as many again as the machine has cores, as each waits on its frames as often as it draws;
// on the Mac, 12, past which more gave nothing.
const AT_ONCE = Math.max(4, Math.round(1.5 * navigator.hardwareConcurrency));

// What exploring every Scene finds, and what every place it reaches shows drawn in every stress state, each found once
// on first ask, as each takes minutes.
let exploring: Promise<Explored> | undefined;
const explored = () => {
  exploring ??= explore();
  return exploring;
};
let everyDrawing: Promise<Found> | undefined;
const drawnEverywhere = () => {
  everyDrawing ??= explored().then(drawEvery);
  return everyDrawing;
};
const DRAWING_EVERY = 10 * 60_000;

describe("Exploring every Scene, tapping every control", () => {
  test("reaches every kind of place and every page of the menu", { timeout: DRAWING_EVERY }, async () => {
    const { reached } = await explored();
    const places = new Set<string>(reached.map(({ look }) => look.showing.place));
    const menus = new Set<string>(reached.map(({ look }) => look.showing.menu));

    expect([
      ...Object.keys(PLACE_KINDS).filter((kind) => !places.has(kind)),
      ...Object.keys(MENU_PAGES).filter((kind) => !menus.has(kind)),
    ]).toEqual([]);
  });

  test("writes one contact sheet for each kind of place, its Shots and Filmstrips together", {
    timeout: DRAWING_EVERY,
  }, async () => {
    await drawnEverywhere();

    expect((await readdir(SHEETS)).sort()).toEqual(
      Object.keys(PLACE_KINDS)
        .map((kind) => `${kind}.png`)
        .sort(),
    );
  });
});

describe("Every place and pop-up reached, in every stress state", () => {
  test("shows every word whole", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).cut.join("\n")).toBe("");
  });

  test("lets nothing behind the pop-up on top be reached", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).reachable.join("\n")).toBe("");
  });

  test("draws each Bubble's divider", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).dividerless.join("\n")).toBe("");
  });

  test("keeps every word and control off the notch and the home bar, and out from under the keyboard", {
    timeout: DRAWING_EVERY,
  }, async () => {
    expect((await drawnEverywhere()).collided.join("\n")).toBe("");
  });
});

describe("The Invite link's QR code, wherever a place reached shows it", () => {
  test("reads as the Invite link, at the default and the largest text size", {
    timeout: DRAWING_EVERY,
  }, async () => {
    const { codes } = await drawnEverywhere();

    expect(codes.read).toBeGreaterThan(0);
    expect(codes.unread.join("\n")).toBe("");
  });

  test("shows whole, with four modules of quiet space around it that nothing covers, as it first opens", {
    timeout: DRAWING_EVERY,
  }, async () => {
    expect((await drawnEverywhere()).codes.covered.join("\n")).toBe("");
  });

  test("has Share link and Copy link shown beside it on an iPhone 15 Pro, with no scrolling", {
    timeout: DRAWING_EVERY,
  }, async () => {
    expect((await drawnEverywhere()).codes.hidden.join("\n")).toBe("");
  });
});

describe("The try page, opened on no Scene", () => {
  test("offers every Scene by name, and picking one opens it", { timeout: 60_000 }, async () => {
    await reachedBy(AT_REST, NO_SCENE, [], async (page) => {
      const offered = await page.getByRole("button").allTextContents();

      await Promise.all([page.waitForURL(tryPage("Host at Start")), tap(page, "Host at Start")]);
      await settled(page);

      expect(offered).toEqual(expect.arrayContaining(["Host at Start", `Host at Start${LONGEST.sceneEnding}`]));
      expect(page.url()).toBe(tryPage("Host at Start"));
      await expect(page.getByRole("button", { name: "Start session", exact: true }).isVisible()).resolves.toBe(true);
    });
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

// Each of MOVING, as exploring reached it.
function movingReached({ reached, tapped }: Explored): Reached[] {
  const byName = new Map([...reached, ...tapped].map((one) => [one.name, one]));
  return MOVING.flatMap((name) => byName.get(name) ?? []);
}

describe("Time on the try page", () => {
  test("drawing a place twice gives the same Shot, motion and all", { timeout: 2 * 60_000 }, async () => {
    const moving = movingReached(await explored());
    const differing: string[] = [];
    for (const one of moving) {
      const shot = () => reachedBy(AT_REST, one.scene, one.taps, (page) => page.screenshot());
      if (!(await shot()).equals(await shot())) {
        differing.push(one.name);
      }
    }

    expect(moving.map(({ name }) => name)).toEqual(MOVING);
    expect(differing).toEqual([]);
  });
});

describe("Overscrolling", () => {
  // Headless WebKit draws no rubber band, so this reads what Safari decides it from: the page's own scroller refusing
  // to be pulled past its ends, which moves everything fixed on it with the page.
  test("pulls nothing on the page past its top or bottom, so its fixed parts stay put", {
    timeout: 60_000,
  }, async () => {
    await reachedBy(AT_REST, "Host, in session", [], async (page) => {
      const pulled = await page.evaluate(() => getComputedStyle(document.documentElement).overscrollBehaviorY);

      expect(pulled).toBe("none");
    });
  });
});

describe("Naming", () => {
  test("tapping a Bubble's words opens no naming card, and tapping its Voice's circle does, anywhere in a full tap's square", {
    timeout: 60_000,
  }, async () => {
    await reachedBy(AT_REST, "Host, in session", [], async (page) => {
      await finger.tap(page, page.getByText(USUAL.firstSaid, { exact: true }).first());
      await settled(page);
      const afterWords = await page.getByRole("dialog").count();
      const circle = page.getByRole("button", { name: `Rename ${USUAL.voice}`, exact: true }).first();
      const at = await circle.boundingBox();
      if (at === null) {
        throw new Error("The first Voice's circle is drawn");
      }
      // A corner of the square a tap must reach, Apple's least, centred on the circle and drawn larger than it.
      const reach = TAP_MIN / 2 - 1;
      await finger.tap(page, { x: at.x + at.width / 2 - reach, y: at.y + at.height / 2 + reach });
      await settled(page);

      expect(afterWords).toBe(0);
      expect(await page.getByRole("dialog", { name: "Who is this?" }).getByRole("textbox").inputValue()).toBe(
        USUAL.voice,
      );
    });
  });
});

describe("The menu's button", () => {
  test("dragging the menu's button to the top left corner docks it there, a margin in from the edge and the clock", {
    timeout: 60_000,
  }, async () => {
    await reachedBy(AT_REST, "Host at Start", [], async (page) => {
      const button = page.getByRole("button", { name: "Menu" });
      const from = await button.boundingBox();
      if (from === null) {
        throw new Error("The menu's button is drawn on Start");
      }

      await finger.drag(page, { x: from.x + from.width / 2, y: from.y + from.height / 2 }, { x: 0, y: 0 });
      await settled(page);

      // The margin is 20, as tokens.css has it, and the iPhone 15 Pro's safe area at the top 59.
      expect(await button.boundingBox()).toMatchObject({ x: 20, y: 79 });
    });
  });
});

describe("The feed", () => {
  test("swiping the feed while it glides to new words stops it where the finger left it", {
    timeout: 60_000,
  }, async () => {
    // The longest figures, on the smallest phone at the largest text, give the longest glide to catch.
    const scene = `Host, in session${LONGEST.sceneEnding}`;
    await onPage({ ...AT_REST, phone: SMALLEST_PHONE, textSize: LARGEST_TEXT }, scene, async (page) => {
      await page.goto(tryPage(scene));
      await steppedUntilGliding(page);
      const screen = page.viewportSize();
      if (screen === null) {
        throw new Error("Every phone has a screen size");
      }

      await finger.swipe(
        page,
        { x: screen.width / 2, y: screen.height / 3 },
        { x: screen.width / 2, y: screen.height / 2 },
      );
      const left = await page.evaluate(() => ({
        at: window.scrollY,
        end: document.documentElement.scrollHeight - window.innerHeight,
      }));
      await settled(page);

      // Further from the end than the finger moved it: the glide stopped before it got there.
      expect(left.end - left.at).toBeGreaterThan(screen.height / 2 - screen.height / 3);
      expect(await page.evaluate(() => window.scrollY)).toBe(left.at);
    });
  });
});

// The stress states a place is drawn in: at rest, then each changed one way from it, the keyboard up only where `typed`
// has a text field; the toolbar collapsed at the largest text, phone and figures too, so they meet the home bar.
const LARGEST_TEXT_STATE: State = { ...AT_REST, name: "largest text", textSize: LARGEST_TEXT };
const SMALLEST_PHONE_STATE: State = { ...AT_REST, name: "smallest phone", phone: SMALLEST_PHONE };
const TOOLBAR_COLLAPSED_STATE: State = { ...AT_REST, name: "toolbar collapsed", toolbar: "collapsed" };
const STATES: readonly State[] = [
  AT_REST,
  TOOLBAR_COLLAPSED_STATE,
  { ...AT_REST, name: "keyboard up", keyboard: true },
  { ...AT_REST, name: "keyboard up, smallest phone", phone: SMALLEST_PHONE, keyboard: true },
  LARGEST_TEXT_STATE,
  { ...LARGEST_TEXT_STATE, name: "largest text, toolbar collapsed", toolbar: "collapsed" },
  SMALLEST_PHONE_STATE,
  { ...AT_REST, name: "largest phone, toolbar collapsed", phone: LARGEST_PHONE, toolbar: "collapsed" },
  { ...AT_REST, name: "longest figures, toolbar collapsed", figures: LONGEST, toolbar: "collapsed" },
];
const statesOf = (typed: boolean) => STATES.filter((state) => typed || !state.keyboard);
// How a place is drawn scrolled too: at rest, to the middle and the bottom; with the toolbar collapsed, to the bottom,
// so the page's end is seen clear of the home bar.
const SCROLLED_TO_BOTTOM = { name: "scrolled to the bottom", to: "bottom" } as const;
const scrolledIn = (state: State) =>
  state === AT_REST
    ? [{ name: "scrolled to the middle", to: "middle" } as const, SCROLLED_TO_BOTTOM]
    : state === TOOLBAR_COLLAPSED_STATE
      ? [SCROLLED_TO_BOTTOM]
      : [];

// Where exploring got: every place, menu page and pop-up reached, each once; every tap made, reaching somewhere new or
// not; and every film made on the way, by its name, with the kind of place its tap landed on.
interface Explored {
  readonly reached: readonly Reached[];
  readonly tapped: readonly Reached[];
  readonly films: ReadonlyMap<string, MotionReport>;
  readonly landed: ReadonlyMap<string, Place["kind"]>;
}
// One place, menu page or pop-up reached, as the Scene `scene` opens then each of `taps` is made, each a control by its
// place among those shown; named by the Scene and the taps' controls, and what it shows.
interface Reached {
  readonly name: string;
  readonly scene: string;
  readonly taps: readonly number[];
  readonly look: Look;
}
// What a page shows: as the pure piece says, the place kind, the sign-in's and the menu as open; and as drawn, the
// place's own look, whether the menu's button sits high, so the menu grows down, each pop-up open by its title, each
// control unfolded, each control a finger can tap, by name, and whether a text field is shown.
interface Look {
  readonly showing: Showing;
  readonly main: string;
  readonly menuHigh: boolean;
  readonly popUps: readonly string[];
  readonly unfolded: readonly string[];
  readonly controls: readonly { readonly at: number; readonly name: string }[];
  readonly typed: boolean;
}
// What tells one place, menu page or pop-up from another: all that `look` shows but its controls. A page of the menu
// covers the place it opens on, so it is told apart by itself; the menu's rows are the place's own, grown up or down.
const keyOf = ({ showing, main, menuHigh, popUps, unfolded }: Look) =>
  [
    ...(showing.menu === "closed" || showing.menu === "rows" ? [showing.place, main] : []),
    showing.signIn,
    showing.menu === "rows" && menuHigh ? "rows grown down" : showing.menu,
    popUps.join(" + "),
    unfolded.join(" + "),
  ].join(" | ");

// Opens every Scene offered but the longest figures' twins, then films a tap of every control shown, a level at a time,
// DEPTH taps deep, tapping on only from what is new; each is named by the first way to it, in Scene and control order.
async function explore(): Promise<Explored> {
  const films = new Map<string, MotionReport>();
  const landed = new Map<string, Place["kind"]>();
  const tapped: Reached[] = [];
  const reachedTo = async (scene: string, taps: readonly number[]): Promise<Reached> => {
    const { found, gestures } = await filmedTo(scene, taps, films);
    landed.set(filmName(scene, gestures), found.showing.place);
    return { name: taps.length === 0 ? scene : filmName(scene, gestures), scene, taps, look: found };
  };
  const seen = new Set<string>();
  const reached: Reached[] = [];
  const fresh = (all: readonly Reached[]) => {
    tapped.push(...all);
    const unseen = all.filter((one) => !seen.has(keyOf(one.look)) && seen.add(keyOf(one.look)));
    reached.push(...unseen);
    return unseen;
  };
  // Every Scene's opening is a place of its own, as each Scene shows its own figures.
  const openings = await eachAtOnce(await scenesOffered(), (scene) => reachedTo(scene, []));
  for (const one of openings) {
    seen.add(keyOf(one.look));
  }
  reached.push(...openings);
  let level: readonly Reached[] = openings;
  for (let depth = 1; depth <= DEPTH; depth++) {
    const tapping = level.flatMap((from) => from.look.controls.map(({ at }) => ({ from, at })));
    level = fresh(await eachAtOnce(tapping, ({ from, at }) => reachedTo(from.scene, [...from.taps, at])));
  }
  await keptClosed();
  return { reached, tapped, films, landed };
}

// Every Scene the try page's picker offers by name, but each one's twin showing the longest figures.
async function scenesOffered(): Promise<string[]> {
  return await reachedBy(AT_REST, NO_SCENE, [], async (page) => {
    const offered = await page.getByRole("button").allTextContents();
    return offered.filter((scene) => !scene.endsWith(LONGEST.sceneEnding));
  });
}

// Does `work` to each of `all`, a few at once, giving what each gives in the same order.
async function eachAtOnce<Each, Gives>(all: readonly Each[], work: (each: Each) => Promise<Gives>): Promise<Gives[]> {
  const given: Gives[] = [];
  let next = 0;
  const worker = async () => {
    for (let at = next++; at < all.length; at = next++) {
      given[at] = await work(all[at] as Each);
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, worker));
  return given;
}

// Opens the try page in `state` on the Scene `scene`, then taps each of `taps` in turn, each a control by its place
// among those shown, letting the page stand still after each. Gives what `look` then finds.
async function reachedBy<Found>(
  state: State,
  scene: string,
  taps: readonly number[],
  look: (page: Page) => Promise<Found>,
): Promise<Found> {
  return await onPage(state, scene, async (page, gestures) => {
    await page.goto(tryPage(scene));
    await settled(page);
    for (const at of taps) {
      await tappedOn(page, at, gestures, state);
    }
    return await look(page);
  });
}

// As reachedBy, at rest, filming the last tap, or the opening if none, into `films`; gives what the page then shows,
// and each tap by the control's name.
async function filmedTo(
  scene: string,
  taps: readonly number[],
  films: Map<string, MotionReport>,
): Promise<{ readonly found: Look; readonly gestures: readonly string[] }> {
  return await onPage(FILMED, scene, async (page, gestures) => {
    const filming = { scene, gestures, films };
    if (taps.length === 0) {
      filmings.set(page, filming);
      await filmed(
        page,
        filming,
        async () => {
          await page.goto(tryPage(scene));
        },
        null,
      );
    } else {
      await page.goto(tryPage(scene));
    }
    await settled(page);
    for (const [made, at] of taps.entries()) {
      if (made === taps.length - 1) {
        filmings.set(page, filming);
      }
      await tappedOn(page, at, gestures, FILMED);
    }
    return { found: await looked(page), gestures };
  });
}

// Does `work` on a page of a browser opened in `state` on the Scene `scene`, telling it each gesture made so far, then
// closes the browser; fails if the page throws.
async function onPage<Gives>(
  state: State,
  scene: string,
  work: (page: Page, gestures: string[]) => Promise<Gives>,
): Promise<Gives> {
  const key = JSON.stringify(state);
  const page = kept.get(key)?.pop() ?? (await (await browserIn(state)).newPage());
  const thrown: string[] = [];
  // A ResizeObserver whose answer resizes what it watches is told again next frame; WebKit reports that as an error.
  const threw = (error: Error) => error.message.startsWith("ResizeObserver loop") || thrown.push(error.message);
  page.on("pageerror", threw);
  const gestures: string[] = [];
  try {
    const given = await work(page, gestures);
    if (thrown.length > 0) {
      throw new Error(`${scene}, then ${gestures.join(", then ")}: the page threw ${thrown.join("; ")}`);
    }
    page.off("pageerror", threw);
    filmings.delete(page);
    kept.set(key, [...(kept.get(key) ?? []), page]);
    return given;
  } catch (failed) {
    await page.context().close();
    throw failed;
  }
}

// Pages left open, by the state their browser is in, each opened afresh on the next Scene asked of that state, as a
// new browser costs more than a page loaded again.
const kept = new Map<string, Page[]>();

// Closes every page left open.
async function keptClosed(): Promise<void> {
  const all = [...kept.values()].flat();
  kept.clear();
  await Promise.all(all.map((page) => page.context().close()));
}

// Taps the control in place `at` among those shown on `page`, once scrolled to, adding it to `gestures` unless the tap
// is filmed, which names it itself; then lets the page stand still.
async function tappedOn(page: Page, at: number, gestures: string[], state: State): Promise<void> {
  const point = await page.evaluate((at) => (window as unknown as Tapping).pointOn(at), at);
  if (point === null) {
    throw new Error(`${gestures.join(", then ")}, in ${state.name}: control ${at} shown is tapped`);
  }
  if (!filmings.has(page)) {
    gestures.push(`tap ${await page.evaluate(namedAt, point)}`);
  }
  await finger.tap(page, point);
  await settled(page);
}

// What `page` shows, as the pure piece says and as drawn.
async function looked(page: Page): Promise<Look> {
  return await page.evaluate(() => {
    const titleOf = (dialog: Element) =>
      document.getElementById(dialog.getAttribute("aria-labelledby") ?? "")?.textContent?.trim() ?? "";
    const live = (element: Element) =>
      element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true });
    const showing = (window as unknown as TryPage).showing();
    if (showing === null) {
      throw new Error("The page is drawn before it is looked at");
    }
    return {
      showing,
      main: document.querySelector("#page > main")?.className ?? "",
      menuHigh: (document.querySelector(".menu-button")?.getBoundingClientRect().top ?? 0) < innerHeight / 2,
      popUps: [...document.querySelectorAll('[role="dialog"][aria-modal="true"]')].filter(live).map(titleOf),
      unfolded: [...document.querySelectorAll('[aria-expanded="true"]')]
        .filter(live)
        .map((control) => control.getAttribute("aria-label") ?? control.textContent?.trim() ?? ""),
      typed: [...document.querySelectorAll("input, textarea")].some(live),
      controls: (window as unknown as Tapping).controlsShown(),
    };
  });
}

// What a check is given on the page's window to find the controls a finger can tap.
interface Tapping {
  // Each control a finger can tap, by its place among the controls shown and by name: those shown and not put away,
  // in the page's order, that a finger reaches uncovered once scrolled to.
  controlsShown(): { readonly at: number; readonly name: string }[];
  // Scrolls the control in place `at` among those shown into view, and gives the point on it to tap; null if none is.
  pointOn(at: number): Point | null;
}

// Run in the page before its own script: what a check finds the controls a finger can tap with.
function tappingGiven(): void {
  // Points across a control, its middle first, where a finger may land on it.
  const pointsOn = (box: DOMRect) =>
    [0.5, 0.25, 0.75, 0.1, 0.9].flatMap((down) =>
      [0.5, 0.25, 0.75, 0.1, 0.9].map((across) => ({
        x: box.left + box.width * across,
        y: box.top + box.height * down,
      })),
    );
  const onScreen = (point: { x: number; y: number }) =>
    point.x >= 0 && point.y >= 0 && point.x < window.innerWidth && point.y < window.innerHeight;
  const tappedAt = (control: Element) => {
    control.scrollIntoView({ block: "nearest" });
    return (
      pointsOn(control.getBoundingClientRect())
        .filter(onScreen)
        .find(
          (point) =>
            document.elementFromPoint(point.x, point.y)?.closest("button, a[href], input, [role=button]") === control,
        ) ?? null
    );
  };
  const shown = () =>
    [...document.querySelectorAll("button, a[href], input, [role=button]")].filter((control) => {
      const box = control.getBoundingClientRect();
      return (
        control.closest("[inert]") === null &&
        !(control as HTMLButtonElement).disabled &&
        box.width > 0 &&
        box.height > 0 &&
        control.checkVisibility({ opacityProperty: true, visibilityProperty: true })
      );
    });
  const tapping: Tapping = {
    controlsShown: () =>
      shown().flatMap((control, place) => {
        const words = control.getAttribute("aria-label") ?? (control as HTMLElement).innerText ?? "";
        return tappedAt(control) === null ? [] : [{ at: place, name: words.replace(/\s+/g, " ").trim().slice(0, 40) }];
      }),
    pointOn: (at) => {
      const control = shown()[at];
      return control === undefined ? null : tappedAt(control);
    },
  };
  Object.assign(window, tapping);
}

// What every place reached shows drawn in every stress state, each breach by the place and state drawn: words cut off,
// controls reachable behind a pop-up, dividers missing, words or controls covered by the phone; of the Invite link's
// QR code, how many read, and where it doesn't, its quiet space is covered, or Share and Copy link are hidden; and each
// Shot taken, by the place pictured.
interface Found {
  readonly collided: readonly string[];
  readonly cut: readonly string[];
  readonly reachable: readonly string[];
  readonly dividerless: readonly string[];
  readonly codes: {
    readonly read: number;
    readonly unread: readonly string[];
    readonly covered: readonly string[];
    readonly hidden: readonly string[];
  };
  readonly shots: ReadonlyMap<string, readonly string[]>;
}

// Draws every place reached in every stress state, a few at once, picturing each for a person to look at, then writes
// each kind of place's contact sheet.
async function drawEvery(explored: Explored): Promise<Found> {
  // A state at a time, so only its browsers are open at once.
  const found: { readonly place: Reached; readonly one: FoundOnce }[] = [];
  for (const state of STATES) {
    const places = explored.reached.filter((place) => statesOf(place.look.typed).includes(state));
    found.push(
      ...(await eachAtOnce(places, async (place) => {
        const one = await reachedBy(state, `${place.scene}${state.figures.sceneEnding}`, place.taps, (page) =>
          foundWhenDrawn(page, place.name, state),
        );
        return { place, one };
      })),
    );
    await keptClosed();
  }
  const all = (pick: (one: FoundOnce) => readonly string[]) => found.flatMap(({ one }) => pick(one)).sort();
  const shots = new Map<string, string[]>();
  for (const { place, one } of found) {
    shots.set(place.name, [...(shots.get(place.name) ?? []), ...one.shots]);
  }
  await contactSheetsWritten(explored, shots);
  return {
    collided: all((one) => one.collided),
    cut: all((one) => one.cut),
    reachable: all((one) => one.reachable),
    dividerless: all((one) => one.dividerless),
    codes: {
      read: found.reduce((sum, { one }) => sum + one.read, 0),
      unread: all((one) => one.unread),
      covered: all((one) => one.covered),
      hidden: all((one) => one.hidden),
    },
    shots,
  };
}
// What one place drawn in one stress state shows, as Found has it, and each Shot taken.
interface FoundOnce {
  readonly collided: readonly string[];
  readonly cut: readonly string[];
  readonly reachable: readonly string[];
  readonly dividerless: readonly string[];
  readonly read: number;
  readonly unread: readonly string[];
  readonly covered: readonly string[];
  readonly hidden: readonly string[];
  readonly shots: readonly string[];
}

// Draws the place reached on `page`, named `name`, in `state`, scrolled too at rest; pictures each for a person to look
// at, and gives what it shows that breaks a rule.
async function foundWhenDrawn(page: Page, name: string, state: State): Promise<FoundOnce> {
  if (state.keyboard) {
    await keyboardRaised(page, state);
    await page.getByRole("textbox").first().focus();
    await settled(page);
  }
  const codes = await codesFound(page, state);
  const once = {
    collided: [] as string[],
    cut: [] as string[],
    reachable: [] as string[],
    dividerless: [] as string[],
  };
  const shots: string[] = [];
  const views = [{ name: state.name, to: null }, ...scrolledIn(state)];
  for (const view of views) {
    if (view.to !== null) {
      if (!(await page.evaluate(scrolledTo, view.to))) {
        continue;
      }
      await settled(page);
    }
    const named = (each: string) => `${name} -- ${view.name}: ${each}`;
    const covering = coveringIn(state);
    const shot = `${name} -- ${view.name}.png`;
    await page.evaluate(coveringDrawn, covering);
    await page.screenshot({ path: `${SHOTS}/${shot}` });
    await page.evaluate(coveringDrawn, null);
    shots.push(shot);
    once.collided.push(...(await page.evaluate(covered, covering)).map((words) => named(`"${words}`)));
    once.cut.push(...(await page.evaluate(cutOff)).map((words) => named(`"${words}`)));
    once.reachable.push(...(await page.evaluate(reachableBehind)).map((control) => named(`${control} can be reached`)));
    if (!(await dividerShown(page, state.figures))) {
      once.dividerless.push(named("a Bubble's divider isn't drawn"));
    }
  }
  return { ...once, ...codes(name), shots };
}

// What the Invite link's QR code on `page`, if any, shows in `state` as it opens, by a place's name: whether it reads and
// Share and Copy link show, at the default and largest text; what covers its quiet space, there and on the SE.
async function codesFound(
  page: Page,
  state: State,
): Promise<(name: string) => Pick<FoundOnce, "read" | "unread" | "covered" | "hidden">> {
  const shown = await page.evaluate(() => {
    // Until the page knows the link, the code is a blank square.
    const code = document.querySelector('[aria-label="QR code of the Invite link"]');
    return (
      code !== null &&
      code.closest("[inert]") === null &&
      code.checkVisibility({ opacityProperty: true }) &&
      (code.querySelector("path")?.getAttribute("d") ?? "") !== ""
    );
  });
  const readFor = [AT_REST, LARGEST_TEXT_STATE].includes(state);
  if (!shown || !(readFor || state === SMALLEST_PHONE_STATE)) {
    return () => ({ read: 0, unread: [], covered: [], hidden: [] });
  }
  const code = await qrRead(page);
  const covered = code === null ? ["it can't be read"] : await page.evaluate(coveringQuietZone, code.zone);
  const hidden = readFor ? await page.evaluate(notWhollyShown, BESIDE_THE_CODE) : [];
  const reads = code?.text === INVITE_LINK;
  return (name) => {
    const named = (each: string) => `${name} -- ${state.name}: ${each}`;
    return {
      read: readFor && reads ? 1 : 0,
      unread: readFor && !reads ? [named(`reads as ${code?.text ?? "nothing"}`)] : [],
      covered: covered.map(named),
      hidden: hidden.map(named),
    };
  };
}
// What the buttons beside the code say.
const BESIDE_THE_CODE = ["Share link", "Copy link"];

// How tall a contact sheet draws each Shot and Filmstrip, in pixels: a third of a phone's screen; guessed.
const SHEET_HEIGHT = 240;

// Writes each kind of place's contact sheet into SHEETS: a row of Shots for each place of that kind reached, in every
// stress state, then the Filmstrip of each tap that landed on that kind, each row named.
async function contactSheetsWritten(explored: Explored, shots: ReadonlyMap<string, readonly string[]>): Promise<void> {
  const context = await browser.newContext();
  try {
    await context.route(`${PAGE}/**`, (route) => {
      const path = decodeURIComponent(new URL(route.request().url()).pathname);
      return path === "/"
        ? route.fulfill({ contentType: "text/html", body: "<!doctype html>" })
        : route.fulfill({ path: `${SHOTS}${path}` });
    });
    await eachAtOnce(Object.keys(PLACE_KINDS), async (kind) => {
      const page = await context.newPage();
      await page.goto(`${PAGE}/`);
      const places = explored.reached.filter(({ look }) => look.showing.place === kind);
      const films = [...explored.landed]
        .filter(([, landed]) => landed === kind)
        .map(([film]) => film)
        .sort();
      const rows = [
        ...places.map((place) => ({ name: place.name, pictures: shots.get(place.name) ?? [] })),
        ...films.map((film) => ({
          name: film,
          pictures: [
            `${film}.filmstrip.png`,
            ...(explored.films.get(film)?.loop === null ? [] : [`${film}.loop.filmstrip.png`]),
          ],
        })),
      ].map(({ name, pictures }) => ({ name, pictures: pictures.map((file) => `/${encodeURIComponent(file)}`) }));
      const sheet = await page.evaluate(sheetDrawn, { rows, height: SHEET_HEIGHT, gap: FILMSTRIP_GAP });
      await writeFile(
        `${SHEETS}/${kind}.png`,
        Uint8Array.from(atob(sheet), (letter) => letter.charCodeAt(0)),
      );
    });
  } finally {
    await context.close();
  }
}

// Run in the page: a contact sheet of `rows`, each its name over its pictures, fetched from the page's own origin, side
// by side, each drawn `height` pixels tall, `gap` apart; given back as a PNG in base64.
async function sheetDrawn({
  rows,
  height,
  gap,
}: {
  rows: readonly { readonly name: string; readonly pictures: readonly string[] }[];
  height: number;
  gap: number;
}): Promise<string> {
  // The height of a row's name, in pixels.
  const LINE = 16;
  const drawn = await Promise.all(
    rows.map(async ({ name, pictures }) => ({
      name,
      pictures: await Promise.all(
        pictures.map(async (url) => createImageBitmap(await (await fetch(url)).blob(), { resizeHeight: height })),
      ),
    })),
  );
  const rowWidth = drawn.map(({ pictures }) => pictures.reduce((sum, picture) => sum + picture.width + gap, 0));
  const canvas = new OffscreenCanvas(Math.max(1, ...rowWidth), Math.max(1, drawn.length * (LINE + height + gap)));
  const look = canvas.getContext("2d");
  if (look === null) {
    throw new Error("A canvas always draws in 2D");
  }
  look.fillStyle = "#fff";
  look.fillRect(0, 0, canvas.width, canvas.height);
  look.font = "12px sans-serif";
  drawn.forEach(({ name, pictures }, row) => {
    const top = row * (LINE + height + gap);
    look.fillStyle = "#000";
    look.fillText(name, 0, top + LINE - 4);
    let left = 0;
    for (const picture of pictures) {
      look.drawImage(picture, left, top + LINE);
      left += picture.width + gap;
    }
  });
  const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: "image/png" })).arrayBuffer());
  let binary = "";
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary);
}

// The quiet space a phone's camera needs around a QR code, in modules, as the QR code's standard (ISO/IEC 18004) asks.
const QUIET_MODULES = 4;

// What the QR code drawn on `page` says, read from a picture of the screen as a phone's camera reads it, light on dark
// too, and the box on the page its quiet space must fill, the code and four modules around it; null if it can't be read.
async function qrRead(page: Page): Promise<{ readonly text: string; readonly zone: Box } | null> {
  const picture = await page.screenshot();
  await page.addScriptTag({ path: QR_READER });
  const read = await page.evaluate(async (png) => {
    const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
    const canvas = new OffscreenCanvas(drawn.width, drawn.height);
    const look = canvas.getContext("2d");
    if (look === null) {
      throw new Error("A canvas always draws in 2D");
    }
    look.drawImage(drawn, 0, 0);
    const { data, width, height } = look.getImageData(0, 0, drawn.width, drawn.height);
    const found = (window as unknown as { jsQR: typeof jsQR }).jsQR(data, width, height, {
      inversionAttempts: "attemptBoth",
    });
    return found === null ? null : { text: found.data, version: found.version, at: found.location, width };
  }, picture.toString("base64"));
  if (read === null) {
    return null;
  }
  // The picture's pixels per CSS pixel, and the code's corners on the page; a version's code is 17 + 4 × it modules wide.
  const scale = read.width / (page.viewportSize()?.width ?? read.width);
  const left = read.at.topLeftCorner.x / scale;
  const top = read.at.topLeftCorner.y / scale;
  const right = read.at.bottomRightCorner.x / scale;
  const bottom = read.at.bottomRightCorner.y / scale;
  const quiet = (QUIET_MODULES * (right - left)) / (17 + 4 * read.version);
  return {
    text: read.text,
    zone: { x: left - quiet, y: top - quiet, width: right - left + 2 * quiet, height: bottom - top + 2 * quiet },
  };
}

// Run in the page: what covers the QR code or its quiet space, `zone`, each once: anything but the code and the surface
// it is drawn on, the first box around it with a colour of its own, up to that surface's edge.
function coveringQuietZone(zone: Box): string[] {
  const code = document.querySelector('[aria-label="QR code of the Invite link"]');
  if (code === null) {
    return ["no QR code is drawn"];
  }
  const own: Element[] = [];
  for (let at = code.parentElement; at !== null; at = at.parentElement) {
    own.push(at);
    if (getComputedStyle(at).backgroundColor !== "rgba(0, 0, 0, 0)") {
      break;
    }
  }
  const found = new Set<string>();
  // Points two CSS pixels apart, closer than the smallest button or edge that could reach in.
  for (let y = zone.y; y <= zone.y + zone.height; y += 2) {
    for (let x = zone.x; x <= zone.x + zone.width; x += 2) {
      const there = document.elementFromPoint(x, y);
      if (there === null) {
        found.add("its quiet space runs off the screen");
      } else if (!(code.contains(there) || own.includes(there))) {
        const button = there.closest("button");
        const name = button?.getAttribute("aria-label") ?? button?.textContent ?? there.className;
        found.add(`${name || there.tagName.toLowerCase()} is in it or its quiet space`);
      }
    }
  }
  return [...found];
}

// Run in the page: each button saying one of `labels` not wholly shown as the page first draws it: off the screen, or
// past the edge of what scrolls it.
function notWhollyShown(labels: readonly string[]): string[] {
  const buttons = [...document.querySelectorAll("button")];
  return labels.filter((label) => {
    const button = buttons.find((each) => each.textContent?.trim() === label && each.closest("[inert]") === null);
    if (button === undefined) {
      return true;
    }
    const at = button.getBoundingClientRect();
    const within = (box: { left: number; top: number; right: number; bottom: number }) =>
      at.left >= box.left - 1 && at.top >= box.top - 1 && at.right <= box.right + 1 && at.bottom <= box.bottom + 1;
    if (!within({ left: 0, top: 0, right: innerWidth, bottom: innerHeight })) {
      return true;
    }
    for (let holder = button.parentElement; holder !== null; holder = holder.parentElement) {
      if (getComputedStyle(holder).overflowY !== "visible" && !within(holder.getBoundingClientRect())) {
        return true;
      }
    }
    return false;
  });
}

// A phone's browser opened in `state`, before any keyboard comes up: its screen, its surroundings and its text size,
// serving the try page.
async function browserIn(state: State): Promise<BrowserContext> {
  const shown = surroundingsIn(state);
  const context = await browser.newContext({
    ...devices[state.phone.device],
    viewport: { width: shown.width, height: shown.height },
    ...(state.pixels === "css" ? { deviceScaleFactor: 1 } : {}),
  });
  await context.addInitScript(surroundedBy, shown);
  await context.addInitScript(visualViewportShown);
  await context.addInitScript(textSized, state.textSize);
  await served(context);
  return context;
}

// What of its screen the page has in `state`, and the safe areas Safari reports there: the toolbar, shown, covers the
// home bar. The keyboard covers the screen's bottom from `shown` down, leaving the page laid out as it was.
function surroundingsIn(state: State): Surroundings {
  const { phone } = state;
  const collapsed = state.toolbar === "collapsed";
  const height = collapsed ? phone.height : phone.toolbarShown;
  return {
    width: phone.width,
    height,
    shown: state.keyboard ? phone.height - phone.keyboard : height,
    safeTop: phone.safeTop,
    safeBottom: collapsed ? phone.safeBottom : 0,
    hardware: [phone.notch, collapsed ? phone.homeBar : null].filter((part) => part !== null),
  };
}
interface Surroundings {
  readonly width: number;
  readonly height: number;
  readonly shown: number;
  readonly safeTop: number;
  readonly safeBottom: number;
  readonly hardware: readonly Box[];
}

// Brings the keyboard up on the page drawn on `page`, as `state` has it, once the page has been told what it shows of
// the screen changed, so what that sets moving is seen to.
async function keyboardRaised(page: Page, state: State): Promise<void> {
  const { height, shown } = surroundingsIn(state);
  await page.evaluate((covered) => (window as unknown as KeyboardFaked).keyboardRaised(covered), height - shown);
}

// Run in the page, before its own script: the safe areas Safari would report, as the page's layout values.
function surroundedBy(surroundings: Surroundings): void {
  const values = new CSSStyleSheet();
  values.replaceSync(
    `:root { --safe-area-top: ${surroundings.safeTop}px; --safe-area-bottom: ${surroundings.safeBottom}px; ` +
      "--safe-area-left: 0px; --safe-area-right: 0px; }",
  );
  document.adoptedStyleSheets = [values];
}

// Run in the page before its own script: Safari's visual viewport, which the keyboard `keyboardRaised` raises shrinks,
// telling the page, while the layout viewport stays whole, as on an iPhone; headless WebKit's never shrinks.
function visualViewportShown(): void {
  let covered = 0;
  const shown = new EventTarget();
  Object.defineProperties(shown, {
    width: { get: () => innerWidth },
    height: { get: () => innerHeight - covered },
    offsetLeft: { value: 0 },
    offsetTop: { value: 0 },
    pageLeft: { get: () => scrollX },
    pageTop: { get: () => scrollY },
    scale: { value: 1 },
  });
  Object.defineProperty(window, "visualViewport", { value: shown });
  window.addEventListener("resize", () => shown.dispatchEvent(new Event("resize")));
  const faked: KeyboardFaked = {
    keyboardRaised: (height) => {
      covered = height;
      shown.dispatchEvent(new Event("resize"));
    },
  };
  Object.assign(window, faked);
}
// What a check is given on the page's window to raise the keyboard `height` CSS pixels over the page's bottom.
interface KeyboardFaked {
  keyboardRaised(height: number): void;
}

// What covers the page in `state`: the phone's notch and home bar, each where it sits, the home bar only where the
// page reaches it; and the keyboard, if up.
function coveringIn(state: State): Covering {
  const { width, height, shown, hardware } = surroundingsIn(state);
  return {
    hardware,
    keyboard: shown < height ? { x: 0, y: shown, width, height: height - shown } : null,
  };
}
interface Covering {
  readonly hardware: readonly Box[];
  readonly keyboard: Box | null;
}

// Run in the page: draws what `covering` has over everything, the notch and home bar black, the keyboard grey, as
// the phone shows them; none takes it away. Nothing on the page can reach or find what is drawn.
function coveringDrawn(covering: Covering | null): void {
  document.querySelector("[data-covering]")?.remove();
  if (covering === null) {
    return;
  }
  const drawn = document.createElement("div");
  drawn.dataset.covering = "";
  drawn.setAttribute("aria-hidden", "true");
  drawn.style.cssText = "position: fixed; inset: 0; pointer-events: none; z-index: 2147483647;";
  const parts = [
    ...covering.hardware.map((part) => ({ part, look: `border-radius: ${part.height / 2}px; background: #000;` })),
    ...(covering.keyboard === null ? [] : [{ part: covering.keyboard, look: "background: #d1d3d9;" }]),
  ];
  for (const { part, look } of parts) {
    const shape = document.createElement("div");
    shape.style.cssText =
      `position: absolute; left: ${part.x}px; top: ${part.y}px; width: ${part.width}px; ` +
      `height: ${part.height}px; ${look}`;
    drawn.append(shape);
  }
  document.body.append(drawn);
}

// Run in the page: each run of words or control `covering` covers: on the notch or the home bar, but what scrolls
// with the page while it can still scroll it out from under them, as on the phone; or kept under the keyboard.
function covered(covering: Covering): string[] {
  const found = new Set<string>();
  // Whether the page can scroll what moves with it out from under `part`: down from under the notch, up from the home bar.
  const scrollsClear = (part: Box) =>
    part.y < innerHeight / 2
      ? window.scrollY > 0
      : window.scrollY < document.documentElement.scrollHeight - innerHeight - 1;
  // The part of `box` left once `from` and each box around it that clips it cut it, or null where none is.
  const shownOf = (from: Element | null, box: DOMRect) => {
    let [left, top, right, bottom] = [box.left, box.top, box.right, box.bottom];
    for (let at = from; at !== null; at = at.parentElement) {
      if (getComputedStyle(at).overflow !== "visible") {
        const edge = at.getBoundingClientRect();
        [left, top, right, bottom] = [
          Math.max(left, edge.left),
          Math.max(top, edge.top),
          Math.min(right, edge.right),
          Math.min(bottom, edge.bottom),
        ];
      }
    }
    return right > left && bottom > top ? { left, top, right, bottom } : null;
  };
  const on = (shown: { left: number; top: number; right: number; bottom: number }, part: Box) =>
    shown.left < part.x + part.width &&
    shown.right > part.x &&
    shown.top < part.y + part.height &&
    shown.bottom > part.y;
  const fixed = (element: Element) => {
    for (let at: Element | null = element; at !== null; at = at.parentElement) {
      if (getComputedStyle(at).position === "fixed") {
        return true;
      }
    }
    return false;
  };
  const live = (element: Element) =>
    element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  // What covers the part of `element` shown, `shown`, as named.
  const coveredBy = (element: Element, shown: { left: number; top: number; right: number; bottom: number }) => {
    const kept = fixed(element);
    if (covering.hardware.some((part) => on(shown, part) && (kept || !scrollsClear(part)))) {
      return "on the notch or the home bar";
    }
    return covering.keyboard !== null && kept && on(shown, covering.keyboard) ? "hidden by the keyboard" : null;
  };
  // The frosted page around a pop-up, which closes it, covers the whole screen and draws nothing on the hardware.
  const coversTheScreen = (box: DOMRect) =>
    box.left <= 0 && box.top <= 0 && box.right >= innerWidth && box.bottom >= innerHeight;
  for (const control of document.querySelectorAll("button, input, a[href], [role=button]")) {
    const box = control.getBoundingClientRect();
    const shown = live(control) && !coversTheScreen(box) ? shownOf(control.parentElement, box) : null;
    const by = shown === null ? null : coveredBy(control, shown);
    if (by !== null) {
      found.add(
        `${control.getAttribute("aria-label") ?? control.textContent?.trim() ?? control.tagName}", a control, ${by}`,
      );
    }
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) {
    const words = text.textContent?.trim() ?? "";
    const holder = text.parentElement;
    if (words === "" || holder === null || !live(holder)) {
      continue;
    }
    const range = document.createRange();
    range.selectNodeContents(text);
    for (const line of range.getClientRects()) {
      const shown = shownOf(holder, line);
      const by = shown === null ? null : coveredBy(holder, shown);
      if (by !== null) {
        found.add(`${words.slice(0, 60)}", words, ${by}`);
      }
    }
  }
  return [...found];
}

// Serves the try page as built, at PAGE, its time moved only by the test.
async function served(context: BrowserContext): Promise<void> {
  await context.route(`${PAGE}/**`, (route) =>
    route.fulfill({ path: `${TRY_FILES}${new URL(route.request().url()).pathname}` }),
  );
  // Time on the page moves only as the test steps it.
  await context.addInitScript(() => Object.assign(window, { timeStepped: true }));
  await context.addInitScript(tappingGiven);
}

// Whether the first Bubble's divider, between its words and the same words heard beneath, shows a device pixel tall
// across most of the Bubble; true where no such Bubble is shown on screen uncovered.
async function dividerShown(page: Page, figures: Figures): Promise<boolean> {
  // Where the words themselves are drawn, apart from any padding or border around them.
  const drawnAt = (element: Element) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    const { x, y, width, height } = range.getBoundingClientRect();
    return { x, y, width, height };
  };
  const said = page.getByText(figures.firstSaid, { exact: true });
  if ((await said.count()) < 2 || (await page.locator('[aria-modal="true"]').count()) > 0) {
    return true;
  }
  const [words, heard] = [await said.nth(0).evaluate(drawnAt), await said.nth(1).evaluate(drawnAt)];
  const screen = page.viewportSize();
  if (screen === null) {
    throw new Error("Every phone a view is drawn on has a screen size");
  }
  const top = words.y + words.height;
  if (top < 0 || heard.y > screen.height) {
    return true;
  }
  const picture = await page.screenshot({ clip: { x: heard.x, y: top, width: heard.width, height: heard.y - top } });
  return await page.evaluate(
    async ({ png, shows }) => {
      const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
      const canvas = new OffscreenCanvas(drawn.width, drawn.height);
      const look = canvas.getContext("2d");
      if (look === null) {
        throw new Error("A canvas always draws in 2D");
      }
      look.drawImage(drawn, 0, 0);
      const { data } = look.getImageData(0, 0, drawn.width, drawn.height);
      // Whether most of a row differs from the band's first row, the Bubble's own surface, in some colour channel: a
      // line drawn across, not something floating over part of it.
      const width = drawn.width;
      const isLine = (row: number) => {
        let differing = 0;
        for (let column = 0; column < width; column++) {
          const [at, above] = [(row * width + column) * 4, column * 4];
          const apart = [0, 1, 2].map((channel) => Math.abs((data[at + channel] ?? 0) - (data[above + channel] ?? 0)));
          differing += Math.max(...apart) > shows ? 1 : 0;
        }
        return differing > width / 2;
      };
      return Array.from({ length: drawn.height }, (_, row) => row).some(isLine);
    },
    { png: picture.toString("base64"), shows: DIVIDER_SHOWS },
  );
}

// Run in the page before its own script: the phone's text-size setting, `textSize`.
function textSized(textSize: number): void {
  document.addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = `html { font-size: ${textSize}px !important; }`;
    document.head.append(style);
  });
}

// Steps the page's time on until nothing that ends, such as a menu growing or words typing in, is still moving; what
// moves for good, such as the waiting card's stripes, is left moving. Fails if the page never stands still.
async function settled(page: Page): Promise<void> {
  await page.evaluate(
    async ({ step, most }) => {
      const tried = window as unknown as TryPage;
      const clock = await tried.clock;
      await tried.stepped(0);
      for (let steps = 0; clock.moving(); steps++) {
        if (steps >= most) {
          throw new Error("The page stands still within the most time a page is stepped for");
        }
        await tried.stepped(step);
      }
    },
    { step: SETTLING_STEP, most: MOST_TIME / SETTLING_STEP },
  );
}

// Run in the page: steps its time on a frame at a time until the waiting card shows the session ready.
async function steppedUntilReady({ step, most }: { step: number; most: number }): Promise<void> {
  const tried = window as unknown as TryPage;
  for (let steps = 0; document.querySelector(".waiting-card[data-ready='true']") === null; steps++) {
    if (steps >= most) {
      throw new Error("The session gets ready within the most time a page is stepped for");
    }
    await tried.stepped(step);
  }
}

// Steps the page's time on, as settled does, only until the page has started gliding down to new words.
async function steppedUntilGliding(page: Page): Promise<void> {
  await page.evaluate(
    async ({ step, most }) => {
      const tried = window as unknown as TryPage;
      await tried.stepped(0);
      for (let steps = 0; window.scrollY === 0; steps++) {
        if (steps >= most) {
          throw new Error("The page glides to new words within the most time a page is stepped for");
        }
        await tried.stepped(step);
      }
    },
    { step: 1 / STEPS_A_SECOND, most: MOST_TIME * STEPS_A_SECOND },
  );
}

// How many steps a second of the page's time is stepped in: as often as a ProMotion iPhone draws.
const STEPS_A_SECOND = 120;
// The most of the page's time, in seconds, a page is stepped on for to stand still: longer than any motion that ends.
const MOST_TIME = 3;
// How far, in seconds, each step goes as the page is let stand still unfilmed: as far as the feed's glide counts one
// frame for, so it glides as it would.
const SETTLING_STEP = 0.1;

// Run in the page: scrolls what scrolls, an open pop-up's words before the page under it, to `to`; false when
// nothing scrolls.
function scrolledTo(to: "middle" | "bottom"): boolean {
  const scrolling = [...document.querySelectorAll<HTMLElement>("body *"), document.documentElement].find((element) => {
    const look = getComputedStyle(element);
    const scrolls = element === document.documentElement || look.overflowY === "auto" || look.overflowY === "scroll";
    return scrolls && element.scrollHeight > element.clientHeight + 1;
  });
  if (scrolling === undefined) {
    return false;
  }
  const room = scrolling.scrollHeight - scrolling.clientHeight;
  scrolling.scrollTop = to === "bottom" ? room : room / 2;
  return true;
}

// Every control a tap, a key or VoiceOver can reach behind the pop-up on top, by its name, run in the page: only the
// pop-up's own, the page around it that closes it, and the menu's ✕ may be. Two pop-ups reached at once are named too.
function reachableBehind(): string[] {
  const reached = [...document.querySelectorAll('[aria-modal="true"]')].filter(
    (one) => one.closest("[inert]") === null,
  );
  const top = reached.at(-1);
  if (top === undefined) {
    return [];
  }
  const controls = [...document.querySelectorAll<HTMLElement>("button, input, a[href], [tabindex]")];
  return [
    ...(reached.length > 1 ? ["a second pop-up"] : []),
    ...controls
      .filter((control) => !top.contains(control) && control.closest("[inert]") === null)
      .map((control) => control.getAttribute("aria-label") ?? control.textContent?.trim() ?? control.tagName)
      .filter((name) => name !== "Close" && name !== "Close menu"),
  ];
}

// Run in the page: each run of words cut off, by an ellipsis or an edge, with what cut it off; words the floating menu
// button covers are judged by eye (DESIGN_STANDARDS.md, No words are ever cut off).
function cutOff(): string[] {
  const cut = new Set<string>();
  // Whether `inside` scrolls up and down within `clipping`, so what lies past its top or bottom is scrolled to.
  const scrollsWithin = (inside: Element, clipping: Element) => {
    for (let at = inside.parentElement; at !== null && at !== clipping; at = at.parentElement) {
      const down = getComputedStyle(at).overflowY;
      if (down === "auto" || down === "scroll") {
        return true;
      }
    }
    return false;
  };
  const shownBy = (element: Element) => {
    // Words a reader can't reach, such as a closed menu's, are put away, not cut off.
    if (element.closest("[inert]") !== null || !element.checkVisibility({ opacityProperty: true })) {
      return "";
    }
    return element instanceof HTMLInputElement
      ? element.placeholder
      : [...element.childNodes]
          .filter((node) => node.nodeType === Node.TEXT_NODE)
          .map((node) => node.textContent ?? "")
          .join("")
          .trim();
  };
  const reachOf = (element: Element) => {
    if (element instanceof HTMLInputElement) {
      return element.getBoundingClientRect();
    }
    const range = document.createRange();
    range.selectNodeContents(element);
    return range.getBoundingClientRect();
  };
  const everything = [...document.querySelectorAll<HTMLElement>("body *")];
  for (const element of everything) {
    const words = shownBy(element);
    // Words written to end in an ellipsis read as cut off, whatever their room.
    if (words.includes("…") || words.includes("...")) {
      cut.add(`${words.slice(0, 60)}", written with an ellipsis`);
    }
    const reach = words ? reachOf(element) : null;
    // Nothing on the Phone page scrolls sideways, so words past the screen's sides are never seen.
    if (reach !== null && reach.width > 0 && (reach.left < -1 || reach.right > window.innerWidth + 1)) {
      cut.add(`${words.slice(0, 60)}", cut off by the screen's edge`);
    }
  }
  for (const clipping of everything) {
    const look = getComputedStyle(clipping);
    const clipsAcross = look.overflowX !== "visible";
    const clipsDown = look.overflowY === "hidden" || look.overflowY === "clip";
    if (look.textOverflow === "ellipsis" && clipping.scrollWidth > clipping.clientWidth + 1) {
      cut.add(`${(clipping.textContent ?? "").trim().slice(0, 60)}", ended in an ellipsis`);
    }
    if (!clipsAcross && !clipsDown) {
      continue;
    }
    const edge = clipping.getBoundingClientRect();
    for (const inside of [clipping, ...clipping.querySelectorAll("*")]) {
      const words = shownBy(inside);
      if (!words) {
        continue;
      }
      const reach = reachOf(inside);
      const across = reach.left < edge.left - 1 || reach.right > edge.right + 1;
      const down = (reach.top < edge.top - 1 || reach.bottom > edge.bottom + 1) && !scrollsWithin(inside, clipping);
      if ((clipsAcross && across && reach.width > 0) || (clipsDown && down && reach.height > 0)) {
        cut.add(`${words.slice(0, 60)}", cut off by .${clipping.className || clipping.tagName.toLowerCase()}`);
      }
    }
  }
  return [...cut];
}

// Touch: a tap is WebKit's own; Playwright's WebKit moves no finger, so a swipe or drag is made up in the page, with no
// touches list and the swipe's scroll done by script, leaving Safari's own scrolling unchecked (ADR 0190).

/** A point on the screen, in CSS pixels from its top left. */
interface Point {
  readonly x: number;
  readonly y: number;
}

const finger = {
  // Taps `place`, a control or a point on the screen.
  tap: (page: Page, place: Locator | Point) =>
    gestured(
      page,
      async () => ("x" in place ? place : middleOf(await place.boundingBox())),
      async () => `tap ${"x" in place ? await page.evaluate(namedAt, place) : await place.evaluate(named)}`,
      () => ("x" in place ? page.touchscreen.tap(place.x, place.y) : place.tap()),
    ),
  // Swipes from `from` to `to`, the page scrolling with the finger as Safari scrolls it.
  swipe: (page: Page, from: Point, to: Point) =>
    gestured(
      page,
      async () => from,
      async () => `swipe ${await page.evaluate(namedAt, from)}`,
      () => page.evaluate(fingerMoved, { from, to, moves: FINGER_MOVES, scrolls: true }),
    ),
  // Drags what is at `from` to `to`, on something that takes the drag itself, so nothing scrolls.
  drag: (page: Page, from: Point, to: Point) =>
    gestured(
      page,
      async () => from,
      async () => `drag ${await page.evaluate(namedAt, from)}`,
      () => page.evaluate(fingerMoved, { from, to, moves: FINGER_MOVES, scrolls: false }),
    ),
};

// The middle of `box`, a control drawn on the page.
function middleOf(box: Box | null): Point {
  if (box === null) {
    throw new Error("A finger taps a control drawn on the page");
  }
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

// Makes the gesture `made` on `page`, filming what it sets moving as `gesture` names it if the page is filmed, from
// where the finger first `touches`.
async function gestured(
  page: Page,
  touches: () => Promise<Point>,
  gesture: () => Promise<string>,
  made: () => Promise<void>,
): Promise<void> {
  const filming = filmings.get(page);
  if (filming === undefined) {
    await made();
    return;
  }
  const touched = await touches();
  filming.gestures.push(await gesture());
  await filmed(page, filming, made, touched);
}

// Run in the page: what a person would call `element`, by the control it is part of: its label or its words.
function named(element: Element): string {
  const control = element.closest("button, a, input, [role]") ?? element;
  const words = control.getAttribute("aria-label") ?? (control as HTMLElement).innerText;
  return words.replace(/\s+/g, " ").trim().slice(0, 40);
}

// Run in the page: what a person would call what is drawn at `at`.
function namedAt(at: Point): string {
  const element = document.elementFromPoint(at.x, at.y);
  const control = element?.closest("button, a, input, [role]") ?? element;
  const words = control?.getAttribute("aria-label") ?? (control as HTMLElement | null)?.innerText ?? "the page";
  return words.replace(/\s+/g, " ").trim().slice(0, 40);
}

// Run in the page: a finger pressed at `from`, moved to `to` in `moves` even moves, scrolling the page with it when it
// `scrolls`, and lifted. Its events all go to what it pressed, as a touch's do.
function fingerMoved({ from, to, moves, scrolls }: { from: Point; to: Point; moves: number; scrolls: boolean }) {
  const pressed = document.elementFromPoint(from.x, from.y);
  if (pressed === null) {
    throw new Error("A finger presses something drawn");
  }
  const sent = (phase: "down" | "move" | "up", at: Point) => {
    // WebKit lets the page capture only a pointer it has, and the one a page always has is numbered 1.
    pressed.dispatchEvent(
      new PointerEvent(`pointer${phase}`, {
        pointerId: 1,
        pointerType: "touch",
        isPrimary: true,
        clientX: at.x,
        clientY: at.y,
        bubbles: true,
        cancelable: true,
        composed: true,
      }),
    );
    const touch = document.createEvent("TouchEvent");
    touch.initEvent({ down: "touchstart", move: "touchmove", up: "touchend" }[phase], true, true);
    pressed.dispatchEvent(touch);
  };
  sent("down", from);
  let was = from;
  for (let move = 1; move <= moves; move++) {
    const at = { x: from.x + ((to.x - from.x) * move) / moves, y: from.y + ((to.y - from.y) * move) / moves };
    if (scrolls) {
      window.scrollBy(was.x - at.x, was.y - at.y);
    }
    sent("move", at);
    was = at;
  }
  sent("up", to);
}

// Motion: what each gesture sets moving, stepped a frame at a time until it stands still, then one loop of what moves
// for good, as a Filmstrip to look at and a Motion report of numbers to quote, written beside the Shots.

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
// What a frame moves less than, in CSS pixels, is weighed as standing still when a jump is weighed against it.
const STANDING_STILL = 1;
// The only properties motion may animate, as the compositor moves them without laying the page out again.
const LAYOUT_FREE = ["transform", "opacity"];
// How many frames a Filmstrip shows, evenly spaced, the first and the last among them.
const FILMSTRIP_FRAMES = 9;
// The gap between a Filmstrip's frames, in CSS pixels; guessed.
const FILMSTRIP_GAP = 8;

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
  // Found by reaching sign-in changes under an open menu, and the menu grown down; its issue is yet to be filed, as
  // drafted beside this spec's notes: an open menu page swapped at once, and its words stepping in.
  "Guest, invited -- tap Join, then tap Menu, then tap Become a Member, then tap Continue with Google": [
    "start snap: div.rows starts 156.64 px off",
  ],
  "Host at Start -- tap Menu, then tap Delete Account, then tap Delete Account": [
    "start snap: div.pop-up-inner starts 241.09 px off",
  ],
  "Host, in session, menu at the top -- tap Menu": [
    "largest jump: div.pop-up-inner moves 3.36 px in frame 24, 3.36 times its neighbours",
  ],
};

describe("Motion", () => {
  test("every Scene opening, and every tap explored, breaks no motion rule but those known", {
    timeout: DRAWING_EVERY,
  }, async () => {
    const { films } = await explored();

    expect(Object.fromEntries([...films].map(([film, report]) => [film, motionBreaches(report).sort()]))).toEqual(
      Object.fromEntries([...films.keys()].map((film) => [film, [...(KNOWN_MOTION_FAILURES[film] ?? [])].sort()])),
    );
  });

  test("the waiting card turning into the button as the session gets ready breaks no motion rule", {
    timeout: 60_000,
  }, async () => {
    const scene = "Host, session ready while waiting";
    await reachedBy(AT_REST, scene, [], async (page) => {
      const filming = { scene, gestures: ["the session gets ready"], films: new Map<string, MotionReport>() };
      await filmed(
        page,
        filming,
        () => page.evaluate(steppedUntilReady, { step: 1 / STEPS_A_SECOND, most: MOST_TIME * STEPS_A_SECOND }),
        null,
      );

      expect([...filming.films.values()].map(motionBreaches)).toEqual([[]]);
    });
  });

  test("filming the same taps again gives the same Motion reports as exploring did", {
    timeout: 2 * 60_000,
  }, async () => {
    const { films } = await explored();
    const again = new Map<string, MotionReport>();
    for (const one of movingReached(await explored())) {
      await filmedTo(one.scene, one.taps, again);
    }

    expect(again.size).toBe(MOVING.length);
    expect(again).toEqual(new Map([...again.keys()].map((film) => [film, films.get(film)])));
  });
});

// A page whose gestures are filmed: the Scene it was opened on, each gesture made on it so far, and every film made,
// by name.
interface Filming {
  readonly scene: string;
  readonly gestures: string[];
  readonly films: Map<string, MotionReport>;
}
const filmings = new WeakMap<Page, Filming>();

// A film's name: the Scene's and each of `gestures` made on it, or its opening if none.
const filmName = (scene: string, gestures: readonly string[]) =>
  `${scene} -- ${gestures.length === 0 ? "opens" : gestures.join(", then ")}`;

// Films `gesture`, made on `page` from where it `touched`, or the opening, into `filming` and beside the Shots, with a
// Shot where it lands; fails if the same film was made before and moved otherwise.
async function filmed(
  page: Page,
  filming: Filming,
  gesture: () => Promise<void>,
  touched: Point | null,
): Promise<void> {
  const name = filmName(filming.scene, filming.gestures);
  let before: Frame | null = null;
  if (filming.gestures.length > 0) {
    await page.evaluate(gestureBegins);
    before = await frameAfter(page, 0);
  }
  const target = touched === null ? null : await page.evaluate(touchedBox, touched);
  await gesture();
  const frames = [await frameAfter(page, 0)];
  // Pictured are the frames the Filmstrip will show, as long as what was set moving says it lasts, then every frame
  // past that, and the last.
  const lasts = Math.ceil((await page.evaluate(motionLeft)) * STEPS_A_SECOND) + 2;
  const foreseen = new Set(filmstripFrames(lasts));
  const pictures = new Map([[0, await page.screenshot({ scale: "css" })]]);
  for (let last = frames[0]; last?.moving; last = frames.at(-1)) {
    if (frames.length > MOST_TIME * STEPS_A_SECOND) {
      throw new Error(`${name}: the motion ends within the most time a page is stepped for`);
    }
    const frame = await frameAfter(page, 1 / STEPS_A_SECOND);
    if (foreseen.has(frames.length) || frames.length >= lasts || !frame.moving) {
      pictures.set(frames.length, await page.screenshot({ scale: "css" }));
    }
    frames.push(frame);
  }
  // What finishing set off has been drawn too.
  await frameAfter(page, 0);
  const after = await frameAfter(page, 0);
  // Each frame the Filmstrip shows, or the one pictured nearest it.
  const pictured = [...pictures.keys()];
  const nearest = (frame: number) =>
    pictured.reduce((best, each) => (Math.abs(each - frame) < Math.abs(best - frame) ? each : best));
  const shown = [...new Set(filmstripFrames(frames.length).map(nearest))].map((frame) => pictures.get(frame));
  await filmstripWritten(
    page,
    `${name}.filmstrip.png`,
    shown.filter((picture) => picture !== undefined),
  );
  // Where the gesture landed, standing still, is its Shot.
  const landed = pictures.get(Math.max(...pictured));
  if (filming.gestures.length > 0 && landed !== undefined) {
    await writeFile(`${SHOTS}/${name} -- landed.png`, landed);
  }
  const loop = after.loop === 0 ? null : await loopFilmed(page, after);
  if (loop !== null) {
    await writeFile(`${SHOTS}/${name}.loop.filmstrip.png`, loop.filmstrip);
  }
  const report = {
    ...motionReported(before ?? frames[0] ?? after, frames, after, target),
    loop: loop?.report ?? null,
  };
  const made = filming.films.get(name);
  if (made !== undefined && JSON.stringify(made) !== JSON.stringify(report)) {
    throw new Error(`${name}: filmed twice, it moved otherwise each time`);
  }
  filming.films.set(name, report);
  await writeFile(`${SHOTS}/${name}.motion.json`, `${JSON.stringify(report, null, 2)}\n`);
}

// The report and Filmstrip of one loop of what moves for good on `page`, from `after`, the page standing still. The
// same loop of the same animations, wherever on whichever page, is filmed once, as it moves the same everywhere.
async function loopFilmed(
  page: Page,
  after: Frame,
): Promise<{ readonly report: LoopReport; readonly filmstrip: Uint8Array }> {
  const looks = JSON.stringify([after.loop, after.animatedForGood]);
  const known = loopsFilmed.get(looks);
  const steps = Math.round(after.loop * STEPS_A_SECOND);
  if (known !== undefined) {
    // Time still passes as it would filmed, so what the page shows next is the same either way.
    await page.evaluate(
      async ({ steps, step }) => {
        for (let at = 0; at < steps; at++) {
          await (window as unknown as TryPage).stepped(step);
        }
      },
      { steps, step: 1 / STEPS_A_SECOND },
    );
    return await known;
  }
  const filming = (async () => {
    const loop = [after];
    const pictures: Picture[] = [];
    const shown = new Set(filmstripFrames(steps + 1));
    for (let step = 0; step <= steps; step++) {
      if (step > 0) {
        loop.push(await frameAfter(page, 1 / STEPS_A_SECOND));
      }
      if (shown.has(step)) {
        pictures.push(await page.screenshot({ scale: "css" }));
      }
    }
    const report = loopReported(loop);
    if (report === null) {
      throw new Error("A loop is filmed over at least its first frame");
    }
    return { report, filmstrip: await filmstripOf(page, pictures) };
  })();
  loopsFilmed.set(looks, filming);
  return await filming;
}
// Each loop filmed, by its length and the animations moving in it.
const loopsFilmed = new Map<string, Promise<{ readonly report: LoopReport; readonly filmstrip: Uint8Array }>>();

// A picture of the screen, as a PNG.
type Picture = Awaited<ReturnType<Page["screenshot"]>>;

// The frames of `frames` a Filmstrip shows, evenly spaced, the first and the last among them.
function filmstripFrames(frames: number): number[] {
  return [
    ...new Set(
      Array.from({ length: FILMSTRIP_FRAMES }, (_, at) => Math.round((at * (frames - 1)) / (FILMSTRIP_FRAMES - 1))),
    ),
  ];
}

// Writes the Filmstrip of `pictures`, a film's frames, as `file` beside the Shots.
async function filmstripWritten(page: Page, file: string, pictures: readonly Picture[]): Promise<void> {
  await writeFile(`${SHOTS}/${file}`, await filmstripOf(page, pictures));
}

// The Filmstrip of `pictures`, a film's frames, drawn on `page`.
async function filmstripOf(page: Page, pictures: readonly Picture[]): Promise<Uint8Array> {
  const filmstrip = await page.evaluate(sideBySide, {
    pictures: filmstripFrames(pictures.length).map((at) => pictures[at]?.toString("base64") ?? ""),
    gap: FILMSTRIP_GAP,
  });
  return Uint8Array.from(atob(filmstrip), (letter) => letter.charCodeAt(0));
}

// One film's Motion report: its numbers and what each is of, and those of one loop of what it set moving for good.
interface MotionReport {
  // How many frames the motion lasted, from the first, drawn as the gesture ends, to the first standing still.
  readonly frames: number;
  // Each property animated other than by the motion module, by what it animates on.
  readonly outsideTheModule: readonly string[];
  // Each property animated that isn't transform or opacity, by what it animates on.
  readonly notLayoutFree: readonly string[];
  readonly largestJump: Jump;
  readonly startSnap: Measured;
  readonly endSnap: Measured;
  // What showed mid-motion though it showed neither as the motion began nor once it settled.
  readonly flashes: readonly string[];
  // How far past where it ends anything went, what isn't declared springy and what is.
  readonly overshoot: Measured;
  readonly springyOvershoot: Measured;
  readonly loop: LoopReport | null;
}
// One loop of what moves for good: how many frames it lasted, and what it animates, jumps and flashes, as above.
interface LoopReport {
  readonly frames: number;
  readonly notLayoutFree: readonly string[];
  readonly largestJump: Jump;
  readonly flashes: readonly string[];
}
// The frame that moved something furthest against the frames on either side of it.
interface Jump {
  readonly times: number;
  readonly px: number;
  readonly what: string;
  readonly frame: number;
}
// The most of one measure, in CSS pixels, and what it was of; nothing where nothing moved.
interface Measured {
  readonly px: number;
  readonly what: string;
}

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

// One frame as the page draws it: everything shown, where on screen, whether it is in something moved springily; every
// property animated since the gesture began, by what it animates on, by motion that ends and motion for good, and those
// animated outside the motion module; whether anything that ends is still moving; and how long one loop of what was set
// moving for good since lasts, in seconds, 0 if nothing was.
interface Frame {
  readonly shown: readonly {
    readonly id: number;
    readonly what: string;
    // What holds it, each drawn, from the nearest out.
    readonly within: readonly number[];
    readonly box: Edges;
    readonly springy: boolean;
  }[];
  readonly animated: readonly string[];
  readonly animatedForGood: readonly string[];
  readonly outside: readonly string[];
  readonly moving: boolean;
  readonly loop: number;
}
// A box's left, top, right and bottom edges, in CSS pixels from the screen's top left.
type Edges = readonly [number, number, number, number];

// Run in the page: how long, in seconds, the longest motion that ends, set off since the gesture began, has left.
function motionLeft(): number {
  const before = (window as unknown as { animatedBefore?: Set<Animation> }).animatedBefore;
  const left = document
    .getAnimations()
    .filter((animation) => !before?.has(animation) && animation.id !== ("endless" satisfies typeof FOR_GOOD))
    .map((animation) => {
      const { endTime, iterations } = animation.effect?.getComputedTiming() ?? {};
      return iterations === Number.POSITIVE_INFINITY
        ? 0
        : (Number(endTime ?? 0) - Number(animation.currentTime ?? 0)) / 1000;
    });
  return Math.max(0, ...left);
}

// Run in the page: the box of what a finger touching `at` touches, the control it is part of, or what is drawn there.
function touchedBox(at: Point): Edges {
  const element = document.elementFromPoint(at.x, at.y);
  const box = (element?.closest("button, a, input, [role]") ?? element)?.getBoundingClientRect();
  return box === undefined ? [at.x, at.y, at.x, at.y] : [box.left, box.top, box.right, box.bottom];
}

// Run in the page as a gesture begins: notes what is animated already, so each frame after gives only what the gesture
// set off.
function gestureBegins(): void {
  Object.assign(window, { animatedBefore: new Set(document.getAnimations()) });
}

// Steps the time of the page on `page` on by `seconds`, if any, waits for it to draw it, and gives the frame drawn.
async function frameAfter(page: Page, seconds: number): Promise<Frame> {
  const { fresh, changed, gone, ...drawn } = await page.evaluate(frameDrawn, seconds);
  const shown = new Map(fresh ? [] : framesShown.get(page));
  for (const id of gone) {
    shown.delete(id);
  }
  for (const each of changed) {
    shown.set(each.id, each);
  }
  framesShown.set(page, shown);
  return { ...drawn, shown: [...shown.values()] };
}
// What each page last showed, by each element's number, as frameAfter last gave it.
const framesShown = new WeakMap<Page, ReadonlyMap<number, Frame["shown"][number]>>();

// Run in the page: as frameAfter, giving only what changed since it was last run on this page, or all, `fresh`, if
// never; each element where it shows, cut to what holds it, keeping one number from frame to frame.
async function frameDrawn(seconds: number): Promise<
  Omit<Frame, "shown"> & {
    readonly fresh: boolean;
    readonly changed: Frame["shown"];
    readonly gone: readonly number[];
  }
> {
  const tried = window as unknown as TryPage;
  const clock = await tried.clock;
  await tried.stepped(seconds);
  const numbered = window as unknown as {
    numbers?: WeakMap<Element, number>;
    counted?: number;
    animatedBefore?: Set<Animation>;
    lastShown?: Map<number, string>;
  };
  const fresh = numbered.numbers === undefined;
  numbered.numbers ??= new WeakMap();
  const numbers = numbered.numbers;
  const named = (element: Element) =>
    `${element.tagName.toLowerCase()}${element.classList.length > 0 ? `.${element.classList[0]}` : ""}`;
  const animations = document.getAnimations();
  const springy = animations
    .filter((animation) => animation.id === ("springy" satisfies Eases))
    .map((animation) => (animation.effect as KeyframeEffect).target);
  // What each element holding others lets them show in, cut by what holds it, as it hides what overflows it; what a
  // fixed element holds is cut by nothing outside it.
  const everywhere = [Number.NEGATIVE_INFINITY, Number.NEGATIVE_INFINITY, Infinity, Infinity] as const;
  const holds = new Map<Element, Edges>();
  const heldIn = (holder: Element | null): Edges => {
    if (holder === null || holder === document.body) {
      return everywhere;
    }
    const known = holds.get(holder);
    if (known !== undefined) {
      return known;
    }
    const style = getComputedStyle(holder);
    const outside = style.position === "fixed" ? everywhere : heldIn(holder.parentElement);
    const at = holder.getBoundingClientRect();
    const cut =
      style.overflowX === "visible" && style.overflowY === "visible"
        ? outside
        : ([
            Math.max(outside[0], at.left),
            Math.max(outside[1], at.top),
            Math.min(outside[2], at.right),
            Math.min(outside[3], at.bottom),
          ] as const);
    holds.set(holder, cut);
    return cut;
  };
  const shown = [];
  for (const element of document.body.querySelectorAll("*")) {
    const whole = element.getBoundingClientRect();
    const cut = getComputedStyle(element).position === "fixed" ? everywhere : heldIn(element.parentElement);
    const left = Math.max(whole.left, cut[0]);
    const top = Math.max(whole.top, cut[1]);
    const at = { left, top, right: Math.min(whole.right, cut[2]), bottom: Math.min(whole.bottom, cut[3]) };
    const drawn = element instanceof HTMLElement || element instanceof SVGSVGElement;
    if (
      !drawn ||
      at.right <= at.left ||
      at.bottom <= at.top ||
      !element.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    ) {
      continue;
    }
    if (!numbers.has(element)) {
      numbered.counted = (numbered.counted ?? 0) + 1;
      numbers.set(element, numbered.counted);
    }
    const within: number[] = [];
    for (let holder = element.parentElement; holder !== null; holder = holder.parentElement) {
      const number = numbers.get(holder);
      if (number !== undefined) {
        within.push(number);
      }
    }
    shown.push({
      id: numbers.get(element) ?? 0,
      what: named(element),
      within,
      box: [at.left, at.top, at.right, at.bottom] as const,
      springy: springy.some((target) => target?.contains(element)),
    });
  }
  // Each shown as last given, so only what changed is given again.
  const last = numbered.lastShown ?? new Map<number, string>();
  const now = new Map(shown.map((each) => [each.id, JSON.stringify(each)]));
  numbered.lastShown = now;
  const notAnimated = ["offset", "computedOffset", "easing", "composite"];
  const animatedBy = (some: readonly Animation[]) =>
    some.flatMap((animation) => {
      const effect = animation.effect as KeyframeEffect;
      const on = `${effect.target === null ? "nothing" : named(effect.target)}${effect.pseudoElement ?? ""}`;
      const properties = new Set(effect.getKeyframes().flatMap((keyframe) => Object.keys(keyframe)));
      return [...properties]
        .filter((property) => !notAnimated.includes(property))
        .map((property) => `${property.replace(/[A-Z]/g, (capital) => `-${capital.toLowerCase()}`)} on ${on}`);
    });
  const started = animations.filter((animation) => !numbered.animatedBefore?.has(animation));
  // What moves for good: what the motion module names so, and anything else that repeats for good.
  const forGood = (animation: Animation) =>
    animation.id === ("endless" satisfies typeof FOR_GOOD) ||
    animation.effect?.getComputedTiming().iterations === Number.POSITIVE_INFINITY;
  const loops = started.filter(forGood).map((animation) => {
    const { delay = 0, duration } = animation.effect?.getComputedTiming() ?? {};
    return (delay + Number(duration ?? 0)) / 1000;
  });
  return {
    fresh,
    changed: shown.filter((each) => last.get(each.id) !== now.get(each.id)),
    gone: [...last.keys()].filter((id) => !now.has(id)),
    animated: animatedBy(started.filter((animation) => !forGood(animation))),
    animatedForGood: animatedBy(started.filter(forGood)),
    outside: animatedBy(started.filter((animation) => animation.id === "")),
    moving: clock.moving(),
    loop: Math.max(0, ...loops),
  };
}

// The Motion report of `frames`, the motion a gesture set off, from the page `before` it to the page `after` it
// settled, and of `loop`, one loop of what it set moving for good after; null if it set nothing so.
function motionReported(
  before: Frame,
  frames: readonly Frame[],
  after: Frame,
  target: Edges | null,
): Omit<MotionReport, "loop"> {
  const first = frames[0] ?? after;
  const last = frames.at(-1) ?? after;
  const everyId = idsIn(frames);
  const moving = movingIn(frames);
  // Off from what was there before: itself; or, new, whichever is nearest of the same kind of thing drawn there, what
  // holds it drawn there, filled, and what was touched, grown out of from within; nothing if it isn't shown yet.
  const startSnaps = moving.map((id) => {
    const start = boxIn(first, id);
    const was = boxIn(before, id);
    const what = whatIs(frames, id);
    const holders = first.shown.find((each) => each.id === id)?.within ?? [];
    const px =
      start === undefined
        ? 0
        : was === undefined
          ? Math.min(
              ...before.shown
                .filter((each) => each.what === what || holders.includes(each.id))
                .map((each) => apart(start, each.box)),
              target === null ? Number.POSITIVE_INFINITY : outside(start, target),
            )
          : apart(start, was);
    return { px: round(px), what };
  });
  // Off from what is there after: itself, or, gone, whatever it shrinks into; nothing if it no longer shows.
  const endSnaps = moving.map((id) => {
    const end = boxIn(last, id);
    const settled = boxIn(after, id);
    const px = end === undefined ? 0 : settled === undefined ? nearest(end, after) : apart(end, settled);
    return { px: round(px), what: whatIs(frames, id) };
  });
  // Past its end, edge by edge, in the way that edge travels.
  const overshoots = moving.map((id) => {
    const boxes = frames.flatMap((frame) => frame.shown.filter((each) => each.id === id));
    const start = boxes[0]?.box ?? [0, 0, 0, 0];
    const end = boxIn(after, id) ?? boxes.at(-1)?.box ?? start;
    const past = Math.max(
      0,
      ...boxes.flatMap(({ box }) =>
        box.map((edge, at) => (edge - (end[at] ?? 0)) * Math.sign((end[at] ?? 0) - (start[at] ?? 0))),
      ),
    );
    return { px: round(past), what: whatIs(frames, id), springy: boxes.some((each) => each.springy) };
  });
  return {
    frames: frames.length,
    outsideTheModule: [...new Set([...frames, after].flatMap((frame) => frame.outside))].sort(),
    notLayoutFree: notLayoutFree(frames.flatMap((frame) => frame.animated)),
    largestJump: largestJump(frames),
    startSnap: most(startSnaps),
    endSnap: most(endSnaps),
    flashes: [
      ...new Set(
        everyId
          .filter((id) => boxIn(first, id) === undefined && boxIn(after, id) === undefined)
          .map((id) => whatIs(frames, id)),
      ),
    ].sort(),
    overshoot: most(overshoots.filter((each) => !each.springy).map(({ px, what }) => ({ px, what }))),
    springyOvershoot: most(overshoots.filter((each) => each.springy).map(({ px, what }) => ({ px, what }))),
  };
}

// The report of `loop`, one loop of what moves for good, its first frame and its last the page as it began and ended;
// null for no loop.
function loopReported(loop: readonly Frame[]): LoopReport | null {
  const first = loop[0];
  const last = loop.at(-1);
  if (first === undefined || last === undefined) {
    return null;
  }
  return {
    frames: loop.length,
    notLayoutFree: notLayoutFree(loop.flatMap((frame) => frame.animatedForGood)),
    largestJump: largestJump(loop),
    flashes: [
      ...new Set(
        idsIn(loop)
          .filter((id) => boxIn(first, id) === undefined && boxIn(last, id) === undefined)
          .map((id) => whatIs(loop, id)),
      ),
    ].sort(),
  };
}

// How far apart two boxes are, by the edge furthest apart.
const apart = (one: Edges, other: Edges) => Math.max(...one.map((edge, at) => Math.abs(edge - (other[at] ?? 0))));
const round = (px: number) => Math.round(px * 100) / 100;
const boxIn = (frame: Frame | undefined, id: number) => frame?.shown.find((each) => each.id === id)?.box;
// How far `box` is from the nearest box drawn in `frame`.
const nearest = (box: Edges, frame: Frame) => Math.min(...frame.shown.map((each) => apart(box, each.box)));
// How far `box` reaches out of `holder`, by the edge furthest out; 0 inside it.
const outside = (box: Edges, holder: Edges) =>
  Math.max(0, holder[0] - box[0], holder[1] - box[1], box[2] - holder[2], box[3] - holder[3]);
const most = (measured: readonly Measured[]) =>
  measured.reduce((top, each) => (each.px > top.px ? each : top), { px: 0, what: "nothing" });
const idsIn = (frames: readonly Frame[]) => [...new Set(frames.flatMap((frame) => frame.shown.map((each) => each.id)))];
const whatIs = (frames: readonly Frame[], id: number) =>
  frames.flatMap((frame) => frame.shown).find((each) => each.id === id)?.what ?? "";

// Each element whose box changes from one of `frames` to the next.
function movingIn(frames: readonly Frame[]): number[] {
  return idsIn(frames).filter((id) =>
    frames.some((frame, at) => {
      const was = boxIn(frames[at - 1], id);
      const now = boxIn(frame, id);
      return was !== undefined && now !== undefined && apart(was, now) > 0;
    }),
  );
}

// The frame of `frames` that moves something furthest against the frames on either side of it.
function largestJump(frames: readonly Frame[]): Jump {
  const jumps = movingIn(frames).flatMap((id) => {
    const steps = frames.map((frame, at) => {
      const was = boxIn(frames[at - 1], id);
      const now = boxIn(frame, id);
      return was === undefined || now === undefined ? 0 : apart(was, now);
    });
    return steps.map((px, frame) => ({
      times: round(px / Math.max(steps[frame - 1] ?? 0, steps[frame + 1] ?? 0, STANDING_STILL)),
      px: round(px),
      what: whatIs(frames, id),
      frame,
    }));
  });
  return jumps.reduce((top, each) => (each.times > top.times ? each : top), {
    times: 0,
    px: 0,
    what: "nothing",
    frame: 0,
  });
}

// Each of `animated` that isn't a layout-free property.
function notLayoutFree(animated: readonly string[]): string[] {
  return [...new Set(animated)]
    .filter((each) => !LAYOUT_FREE.some((property) => each.startsWith(`${property} on `)))
    .sort();
}

// Run in the page: the PNG pictures `pictures`, given and given back in base64, side by side, `gap` CSS pixels apart.
async function sideBySide({ pictures, gap }: { pictures: readonly string[]; gap: number }): Promise<string> {
  const drawn = await Promise.all(
    pictures.map(async (png) => createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob())),
  );
  const width = drawn.reduce((sum, each) => sum + each.width + gap, -gap);
  const canvas = new OffscreenCanvas(width, Math.max(...drawn.map((each) => each.height)));
  const look = canvas.getContext("2d");
  if (look === null) {
    throw new Error("A canvas always draws in 2D");
  }
  let left = 0;
  for (const each of drawn) {
    look.drawImage(each, left, 0);
    left += each.width + gap;
  }
  const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: "image/png" })).arrayBuffer());
  let binary = "";
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary);
}
