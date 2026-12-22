// A phone in hand: the browser, held within the Mac's memory budget, and pages opened in it on the try page as an
// iPhone in a Stress state shows them, a few at once, each page's time moved only by stepping it.

import { env } from "node:process";
import { type BrowserContext, devices, type Page, webkit } from "playwright";
import { build } from "vite";
import type { TryPage } from "../../scripted/src/try";
import { timed } from "./drawing_files";

/** @public A point on the page as it shows, in CSS pixels from its top left. */
export interface Point {
  readonly x: number;
  readonly y: number;
}
// A box's left, top, right and bottom edges, in CSS pixels from the page's top left.
export type Edges = readonly [number, number, number, number];
// A picture of the screen, as a PNG.
export type Picture = Awaited<ReturnType<Page["screenshot"]>>;

/** @public A box on the page, in CSS pixels from its top left. */
export interface Box {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

/** @public One way a place is drawn: on which phone, with Safari's toolbar shown or collapsed, at which body text size
 * in CSS pixels, with which figures, with the keyboard up or not (only where the place has a text field), each view
 * drawn scrolled too, by its name; whether the QR code is measured where it shows, and a glide caught as a Scene opens. */
export interface StressState {
  readonly name: string;
  readonly phone: "iPhone 15 Pro" | "iPhone 15 Pro Max" | "iPhone SE";
  readonly toolbar: "shown" | "collapsed";
  readonly textSize: number;
  readonly figures: "usual" | "longest";
  readonly keyboard: boolean;
  readonly scrolled: readonly { readonly name: string; readonly to: "middle" | "bottom" }[];
  readonly codeMeasured: boolean;
  readonly glideCaught: boolean;
}

const PAGE = "https://voicewell.test";
export const TRY_FILES = "phone_page/try_dist";
// The name of no Scene, which opens the try page on its picker.
export const NO_SCENE = "";
// The try page's address opened on the Scene `scene`.
export const tryPage = (scene: string) => `${PAGE}/try.html?${new URLSearchParams({ scene })}`;

// The figures a view's Scene shows, as far as the Harness taps or looks for them: the ones a session usually has, or
// the longest a real one does, and what the names of Scenes showing them end in.
export interface Figures {
  readonly sceneEnding: string;
  readonly firstSaid: string;
}
export const FIGURES: Readonly<Record<StressState["figures"], Figures>> = {
  usual: { sceneEnding: "", firstSaid: "Did you remember to bring the charger?" },
  longest: {
    sceneEnding: ", longest figures",
    firstSaid:
      "i just love how responsive things are but i don't know whether it will hold up once everybody in the room starts talking over each other",
  },
};

// An iPhone as the page meets it, upright in Safari, in CSS pixels from the screen's top left: its screen; where the page
// starts, below the status bar, so Safari reports no safe area at the top; where it ends with Safari's toolbar shown
// (collapsed, it ends with the screen); the safe area at the bottom then; the keyboard's height; its notch and home bar.
interface Handset {
  readonly width: number;
  readonly height: number;
  readonly pageTop: number;
  readonly pageBottom: number;
  readonly safeBottom: number;
  readonly keyboard: number;
  readonly notch: Box | null;
  readonly homeBar: Box | null;
}
// Measured, but where marked guessed: UIKit's safe area at the bottom, the owner's iPhone 15 Pro's keyboard with its
// AutoFill bar, and Apple's island and home bar.
const PHONES: Readonly<Record<StressState["phone"], Handset>> = {
  "iPhone 15 Pro": {
    width: 393,
    height: 852,
    // Measured on the owner's iPhone 14 Pro, whose screen is the same size (ADR 0190).
    pageTop: 59,
    pageBottom: 754,
    safeBottom: 34,
    keyboard: 386,
    notch: { x: (393 - 126) / 2, y: 11, width: 126, height: 37 },
    homeBar: { x: (393 - 134) / 2, y: 852 - 13, width: 134, height: 5 },
  },
  "iPhone 15 Pro Max": {
    width: 430,
    height: 932,
    // Guessed: as far from the screen's top and bottom as the iPhone 15 Pro's.
    pageTop: 59,
    pageBottom: 932 - (852 - 754),
    safeBottom: 34,
    keyboard: 346 + 50,
    notch: { x: (430 - 126) / 2, y: 11, width: 126, height: 37 },
    homeBar: { x: (430 - 134) / 2, y: 932 - 13, width: 134, height: 5 },
  },
  "iPhone SE": {
    width: 320,
    height: 568,
    // Guessed: between its status bar and two 44-pixel bars.
    pageTop: 20,
    pageBottom: 568 - 2 * 44,
    safeBottom: 0,
    keyboard: 253 + 50,
    notch: null,
    homeBar: null,
  },
};

// A Stress state as the Harness draws it, its phone and figures known, on the try page built in the folder `site`, and
// pictured in the phone's own pixels, or fewer to a CSS pixel, which draws faster: one, as Filmstrips are, or two.
export interface State extends Omit<StressState, "phone" | "figures"> {
  readonly device: StressState["phone"];
  readonly phone: Handset;
  readonly figures: Figures;
  readonly pixels: "phone" | 1 | 2;
  readonly site: string;
}
export const stateOf = (state: StressState): State => ({
  ...state,
  device: state.phone,
  phone: PHONES[state.phone],
  figures: FIGURES[state.figures],
  pixels: "phone",
  site: TRY_FILES,
});
// How the phone is held as a Screen's opening and taps are filmed: an iPhone 15 Pro, its toolbar shown, at the default text size,
// pictured a CSS pixel to a pixel.
export const FILMED: State = {
  ...stateOf({
    name: "filmed",
    phone: "iPhone 15 Pro",
    toolbar: "shown",
    textSize: 17,
    figures: "usual",
    keyboard: false,
    scrolled: [],
    codeMeasured: false,
    glideCaught: false,
  }),
  pixels: 1,
};

// Pages open at once at most, as many as the memory budget holds now: half as many again as the machine has cores, as
// each waits on its frames as often as it draws; on the Mac, 12, past which more gave nothing.
const AT_ONCE = Math.max(4, Math.round(1.5 * navigator.hardwareConcurrency));

// The Mac's memory budget, from which the Harness reserves a WebKit browser and each page it opens at once.
const {
  webkitReserved,
}: {
  webkitReserved(): Promise<{ grownToward(pages: number): Promise<number> }>;
} = await import("../../../scripts/memory_budget.mjs" as string);

// The browser every page is opened in, and the memory it holds, once the try page is built, on first need. Both end
// with the run's process, which ends WebKit's and gives the memory back, so a test never says when it is done.
let reserved: ReturnType<typeof webkitReserved> | undefined;
let browser: Promise<Awaited<ReturnType<typeof webkit.launch>>> | undefined;
export const browserOpened = () => {
  browser ??= (async () => {
    const built = timed("building the try page", () => build({ configFile: "vite.try.config.ts", logLevel: "error" }));
    // A failed build is met where it is awaited, once the browser is open.
    built.catch(() => undefined);
    reserved = timed("waiting for the memory budget", webkitReserved);
    await reserved;
    // WebKit's optimizing compilers cost more than they save in a Drawing's short pages: measured, a third of their
    // time. Each page's process takes them off only as named for XPC.
    const launched = await webkit.launch({ env: { ...env, __XPC_JSC_useDFGJIT: "0", __XPC_JSC_useFTLJIT: "0" } });
    await built;
    return launched;
  })();
  return browser;
};

// Does `work` on each of `all`, as many at once as the memory budget holds pages, giving each result in order, each
// told its worker's last kind if another; a worker keeps to its kind while any is left, then takes the least worked.
export async function eachAtOnce<Each, Gives, Kind>(
  all: readonly Each[],
  work: (each: Each, leaving: Kind | undefined) => Promise<Gives>,
  kind: (each: Each) => Kind = () => undefined as Kind,
): Promise<Gives[]> {
  await browserOpened();
  const held = await reserved;
  if (held === undefined) {
    throw new Error("The memory is held once the browser is opened");
  }
  const given: Gives[] = [];
  const left = all.map((_, at) => at);
  const workersOn = new Map<Kind, number>();
  const on = (at: number) => workersOn.get(kind(all[at] as Each)) ?? 0;
  const worker = async () => {
    let was: { readonly kind: Kind } | undefined;
    while (left.length > 0) {
      const same = was === undefined ? -1 : left.findIndex((at) => kind(all[at] as Each) === was?.kind);
      const fewest = left.reduce((best, at, place) => (on(at) < on(left[best] as number) ? place : best), 0);
      const [at = 0] = left.splice(same < 0 ? fewest : same, 1);
      const now = kind(all[at] as Each);
      const leaving = was !== undefined && was.kind !== now ? was.kind : undefined;
      if (was?.kind !== now) {
        if (was !== undefined) {
          workersOn.set(was.kind, (workersOn.get(was.kind) ?? 1) - 1);
        }
        workersOn.set(now, (workersOn.get(now) ?? 0) + 1);
      }
      was = { kind: now };
      given[at] = await work(all[at] as Each, leaving);
    }
  };
  await Promise.all(Array.from({ length: await held.grownToward(AT_ONCE) }, worker));
  return given;
}

// Does `work` on each of `all` as eachAtOnce does, a worker keeping to one state, whose pages are closed as it leaves it;
// none is left open once done.
export async function eachInItsState<Each extends { readonly state: State }, Gives>(
  all: readonly Each[],
  work: (each: Each) => Promise<Gives>,
): Promise<Gives[]> {
  const given = await eachAtOnce(
    all,
    async (each, leaving: State | undefined) => {
      if (leaving !== undefined) {
        await keptClosed((other) => other.name === leaving.name && other.site === leaving.site);
      }
      return await work(each);
    },
    ({ state }) => state,
  );
  await keptClosed();
  return given;
}

// Does `work` on a page in `state` for the Scene `scene`, told each gesture made, then keeps the page; fails, naming
// the Scene, gestures and state, if the page throws or an action outlasts the guard.
export async function onPage<Gives>(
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
      throw new Error(`the page threw ${thrown.join("; ")}`);
    }
    page.off("pageerror", threw);
    kept.set(key, [...(kept.get(key) ?? []), page]);
    return given;
  } catch (failed) {
    await page.context().close();
    // An action that outlasted the guard says what it was on its first line, and a page that broke may say why too.
    const [said] = String((failed as Error).message).split("\n");
    const why = [...new Set([said, ...thrown.map((each) => `the page threw ${each}`)])].join("; ");
    throw new Error(`${[scene, ...gestures].join(", then ")}, ${state.name}: ${why}`, { cause: failed });
  }
}

// How long, in milliseconds of the machine's clock, a page is given for any one action before it counts as stuck:
// guessed, many times what one took in a full Drawing. Every wait for the page itself is counted in stepped time.
const GUARD = 2_000;

// Pages left open, by the state their browser is in, for the next Screen asked of that state, as loading a page costs
// far more than opening another Screen on one.
const kept = new Map<string, Page[]>();

// Closes every page left open, or those in the states `done` picks.
export async function keptClosed(done: (state: State) => boolean = () => true): Promise<void> {
  const closing = [...kept].filter(([key]) => done(JSON.parse(key) as State));
  for (const [key] of closing) {
    kept.delete(key);
  }
  await Promise.all(closing.flatMap(([, pages]) => pages).map((page) => page.context().close()));
}

// A phone's browser opened in `state`, before any keyboard comes up: its screen, its surroundings and its text size,
// serving the try page.
async function browserIn(state: State): Promise<BrowserContext> {
  const shown = surroundingsIn(state);
  const context = await (await browserOpened()).newContext({
    ...devices[state.device],
    viewport: { width: shown.width, height: shown.height },
    ...(state.pixels === "phone" ? {} : { deviceScaleFactor: state.pixels }),
  });
  context.setDefaultTimeout(GUARD);
  await context.addInitScript(surroundedBy, shown);
  await context.addInitScript(visualViewportShown);
  await context.addInitScript(textSized, state.textSize);
  await context.route(`${PAGE}/**`, (route) =>
    route.fulfill({ path: `${state.site}${new URL(route.request().url()).pathname}` }),
  );
  // Time on the page moves only as the Harness steps it.
  await context.addInitScript(() => Object.assign(window, { timeStepped: true }));
  for (const given of pageScripts) {
    await context.addInitScript(given);
  }
  return context;
}
// What every page is given to run before its own script, each by the module that runs it.
const pageScripts: (() => void)[] = [];
export const givenEveryPage = (script: () => void) => pageScripts.push(script);

// The page's size in `state`, how much of it shows above the keyboard, which leaves it laid out as it was, the safe area at
// its bottom, and the phone's own parts, from the page's top left: the toolbar, shown, covers the home bar.
function surroundingsIn(state: State): Surroundings {
  const { phone } = state;
  const collapsed = state.toolbar === "collapsed";
  const { top, bottom } = pageOnScreen(state);
  const height = bottom - top;
  return {
    width: phone.width,
    height,
    shown: state.keyboard ? phone.height - phone.keyboard - top : height,
    safeBottom: safeBottomIn(state),
    hardware: [phone.notch, collapsed ? phone.homeBar : null]
      .filter((part) => part !== null)
      .map((part) => ({ ...part, y: part.y - top })),
  };
}
// Where on the phone's screen the page starts and ends in `state`, the keyboard aside. That it ends with the screen once
// the toolbar collapses is guessed.
export function pageOnScreen(state: State): { top: number; bottom: number } {
  const { phone, toolbar } = state;
  return { top: phone.pageTop, bottom: toolbar === "collapsed" ? phone.height : phone.pageBottom };
}
// How far above the page's bottom Safari reports the home bar's safe area starts in `state`; the toolbar, shown, covers it.
export const safeBottomIn = ({ phone, toolbar }: State): number => (toolbar === "collapsed" ? phone.safeBottom : 0);
interface Surroundings {
  readonly width: number;
  readonly height: number;
  readonly shown: number;
  readonly safeBottom: number;
  readonly hardware: readonly Box[];
}

// Brings the keyboard up on `page`, as `state` has it, focused on its first text field, once the page has been told
// what it shows of the screen changed, so what that sets moving is seen to.
export async function keyboardRaised(page: Page, state: State): Promise<void> {
  const { height, shown } = surroundingsIn(state);
  await page.evaluate((covered) => (window as unknown as KeyboardFaked).keyboardRaised(covered), height - shown);
  await page.getByRole("textbox").first().focus();
  await settled(page);
}

// Takes the keyboard `keyboardRaised` brought up on `page` away again.
export const keyboardLowered = (page: Page) =>
  page.evaluate(() => (window as unknown as KeyboardFaked).keyboardRaised(0));

// Has Safari show or shrink its controls on `page` while it is open, as `state` has them, and lets it stand still.
export async function controlsChanged(page: Page, state: State): Promise<void> {
  const shown = surroundingsIn(state);
  await page.evaluate(surroundedBy, shown);
  await page.setViewportSize({ width: shown.width, height: shown.height });
  await settled(page);
}

// Run in the page, before its own script or as they change: the safe areas Safari would report, as its layout values.
function surroundedBy(surroundings: Surroundings): void {
  const values = new CSSStyleSheet();
  values.replaceSync(
    `:root { --safe-area-top: 0px; --safe-area-bottom: ${surroundings.safeBottom}px; ` +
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
// What a page is given on its window to raise the keyboard `height` CSS pixels over the page's bottom.
interface KeyboardFaked {
  keyboardRaised(height: number): void;
}

// Run in the page before its own script: the phone's text-size setting, `textSize`.
function textSized(textSize: number): void {
  document.addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = `html { font-size: ${textSize}px !important; }`;
    document.head.append(style);
  });
}

/** What covers the page in `state`, from the page's top left: the phone's notch and home bar, each where it sits, the
 * notch above the page, the home bar only where the page reaches it; and the keyboard, if up. */
export interface Covering {
  readonly hardware: readonly Box[];
  readonly keyboard: Box | null;
}
export function coveringIn(state: State): Covering {
  const { width, height, shown, hardware } = surroundingsIn(state);
  return {
    hardware,
    keyboard: shown < height ? { x: 0, y: shown, width, height: height - shown } : null,
  };
}

// How many steps a second of the page's time is stepped in: as often as a ProMotion iPhone draws.
export const STEPS_A_SECOND = 120;
// The most of the page's time, in seconds, a page is stepped on for to stand still: longer than any motion that ends.
export const MOST_TIME = 3;
// How far, in seconds, each step goes as the page is let stand still unfilmed: as far as the feed's glide counts one
// frame for, so it glides as it would.
export const SETTLING_STEP = 0.1;

// Steps the page's time on until nothing that ends, such as a menu growing, is still moving; what moves for good, such
// as the waiting card's stripes, is left moving. Fails if the page never stands still.
export async function settled(page: Page): Promise<void> {
  await page.evaluate(
    async ({ step, most }) => {
      const tried = window as unknown as TryPage;
      const clock = tried.clock();
      await tried.stepped(0);
      for (let steps = 0; clock.moving(); steps++) {
        if (steps >= most) {
          throw new Error("The page stands still within the most time a page is stepped for");
        }
        await tried.stepped(step, true);
      }
    },
    { step: SETTLING_STEP, most: MOST_TIME / SETTLING_STEP },
  );
}

// Steps the page's time on, `step` seconds at a time and unseen, until `until` holds in the page or `most` seconds have
// passed; gives whether it held.
export async function steppedUntil(
  page: Page,
  until: "gliding" | "moving",
  most: number,
  step: number,
): Promise<boolean> {
  return await page.evaluate(
    async ({ until, step, steps }) => {
      const tried = window as unknown as TryPage;
      const clock = tried.clock();
      const holds = () => (until === "gliding" ? window.scrollY > 0 : clock.moving());
      await tried.stepped(0);
      for (let at = 0; !holds(); at++) {
        if (at >= steps) {
          return false;
        }
        await tried.stepped(step, true);
      }
      return true;
    },
    { until, step, steps: Math.round(most / step) },
  );
}
