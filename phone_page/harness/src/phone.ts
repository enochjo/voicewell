// A phone in hand: each Screen opened on the try page as an iPhone in a Stress state shows it, standing still, on pages
// kept open for the next Screen, as many as the Mac's memory budget holds.

import { execFile } from "node:child_process";
import { env } from "node:process";
import { promisify } from "node:util";
import { type Browser, devices, type Page, webkit } from "playwright";
import type { TryPage } from "../../scripted/src/try";
import { keyboardGiven, keyboardRaised } from "./keyboard";
import { readingGiven } from "./reading";
import { PHONES, STATES, type StressState, surroundingsIn } from "./stress_states";

// The try page as this checkout builds it, apart, as shipped, and where it is served from in the browser.
const TRY_FILES = "phone_page/try_dist";
const ORIGIN = "https://voicewell.test";

const { webkitReserved }: { webkitReserved(): Promise<{ grownToward(pages: number): Promise<number> }> } = await import(
  "../../../scripts/running_tests/memory_budget.mjs" as string
);

// The pages opened here are the try page.
declare global {
  interface Window extends TryPage {}
}

// The browser, opened on first need, and how many Screens' pages it may hold open. It goes as the run's process ends, so
// nobody says when it is done.
let opening: Promise<{ readonly browser: Browser; readonly most: number }> | undefined;
const webkitOpen = () => {
  opening ??= (async () => {
    await promisify(execFile)(
      "node_modules/.bin/vite",
      ["build", "--config", "vite.try.config.ts", "--logLevel", "error"],
      { env: { ...env, NODE_ENV: "production" } },
    );
    const reserved = await webkitReserved();
    // One more is for a picture that is laid out on a page of its own.
    const held = await reserved.grownToward(STATES.length + 1);
    // WebKit's optimizing compilers cost more than they save on such short pages: measured, a third of their time. Each
    // page's process takes them off only as named for XPC.
    const browser = await webkit.launch({ env: { ...env, __XPC_JSC_useDFGJIT: "0", __XPC_JSC_useFTLJIT: "0" } });
    return { browser, most: Math.max(1, held - 1) };
  })();
  return opening;
};

// A page left open in a Stress state for the next Screen, as loading one costs more than opening another Screen on it.
interface Kept {
  readonly state: StressState;
  readonly page: Page;
  // What the page threw since it was last looked at.
  readonly thrown: string[];
}
const idle: Kept[] = [];
let held = 0;

async function pageIn(state: StressState): Promise<Kept> {
  const at = idle.findIndex((kept) => kept.state.name === state.name);
  if (at >= 0) {
    return idle.splice(at, 1)[0] as Kept;
  }
  const { browser, most } = await webkitOpen();
  if (held === most) {
    await idle.shift()?.page.context().close();
  } else {
    held++;
  }
  const { phone, textSize } = state;
  const { height, safeBottom } = surroundingsIn(state);
  const { device, width, pageBottom, pageTop } = PHONES[phone];
  const context = await browser.newContext({
    ...devices[device],
    viewport: { width, height },
    // One wherever the Mac is, and not the Receipts' own, UTC.
    timezoneId: "Asia/Seoul",
  });
  // The bar a Mac scrolls by takes the taps on what lies at the right edge, as an iPhone's doesn't. WebKit takes the
  // page's height with Safari's controls showing for however tall it is, and has no safe area.
  await context.addInitScript(
    (styles) => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(styles);
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      Object.assign(window, { timeStepped: true });
    },
    `html::-webkit-scrollbar { display: none; }
    html { font-size: ${textSize}px !important; }
    :root { --safe-area-top: 0px; --safe-area-right: 0px; --safe-area-bottom: ${safeBottom}px; --safe-area-left: 0px;
      --shortest-page: ${pageBottom - pageTop}px; }`,
  );
  await keyboardGiven(context);
  await context.addInitScript(readingGiven);
  await context.route(`${ORIGIN}/**`, (route) =>
    route.fulfill({ path: `${TRY_FILES}${new URL(route.request().url()).pathname}` }),
  );
  const page = await context.newPage();
  const thrown: string[] = [];
  page.on("pageerror", ({ message }) => thrown.push(message));
  await page.goto(`${ORIGIN}/try.html`);
  // Until something has the focus by a tap, WebKit rings what the page itself focuses, though a person got there by one.
  await page.evaluate(() => {
    const tapped = document.createElement("div");
    tapped.tabIndex = -1;
    tapped.style.cssText = "position: fixed; inset: 0;";
    tapped.addEventListener("click", () => tapped.remove());
    document.body.append(tapped);
  });
  await page.touchscreen.tap(1, 1);
  return { state, page, thrown };
}

// Opens `screen` in each of `states`, many at once, and does `work` on each page once it stands still. With the keyboard
// up, only a Screen with a text field is opened. Gives what each gave, in order, and how each page failed, naming its state.
export async function inEach<Gives>(
  screen: string,
  states: readonly StressState[],
  work: (page: Page, state: StressState) => Promise<Gives>,
): Promise<{ readonly given: readonly Gives[]; readonly failed: readonly string[] }> {
  const given = new Map<number, Gives>();
  const failed: string[] = [];
  const left = [...states.entries()];
  const worker = async () => {
    for (let next = left.shift(); next !== undefined; next = left.shift()) {
      const [at, state] = next;
      const kept = await pageIn(state);
      const { page, thrown } = kept;
      try {
        // On the picker first, so what opens hears nothing of a scroll before it.
        await keyboardRaised(page, 0);
        for (const scene of [null, { name: screen, figures: state.figures }]) {
          await page.evaluate((named) => window.sceneOpened(named), scene);
          await settled(page);
        }
        const fields = page.getByRole("textbox");
        if (!state.keyboard || (await fields.count()) > 0) {
          const { keyboard } = surroundingsIn(state);
          if (keyboard !== null) {
            await keyboardRaised(page, keyboard.height);
            await fields.first().focus();
            await settled(page);
          }
          given.set(at, await work(page, state));
        }
      } catch (stopped) {
        thrown.push((stopped as Error).message);
      }
      failed.push(...thrown.splice(0).map((message) => `${state.name}: ${message}`));
      idle.push(kept);
    }
  };
  const { most } = await webkitOpen();
  await Promise.all(Array.from({ length: Math.min(most, states.length) }, worker));
  return { given: states.flatMap((_, at) => (given.has(at) ? [given.get(at) as Gives] : [])), failed };
}

// Does `work` on an empty page of no phone's, `size` CSS pixels at two pixels each, for laying a picture out on.
export async function onAnEmptyPage<Gives>(
  size: { readonly width: number; readonly height: number },
  work: (page: Page) => Promise<Gives>,
): Promise<Gives> {
  const page = await (await webkitOpen()).browser.newPage({ viewport: { ...size }, deviceScaleFactor: 2 });
  try {
    return await work(page);
  } finally {
    await page.close();
  }
}

// Steps the page's time on until nothing that ends still moves; what moves for good, such as the Speaking cue, goes on.
export const settled = (page: Page): Promise<void> => page.evaluate(() => window.settled());
