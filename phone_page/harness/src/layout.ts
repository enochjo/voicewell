// The rules every Screen's layout is held to.

import type jsQR from "jsqr";
import type { Page } from "playwright";
import { nothingIsHidden } from "./hidden";
import { dimmingRunsPastBothEnds, nothingPinnedIsCutOff, placesReachBothEnds } from "./page_ends";
import { over, ROUNDING, type Rule } from "./rule";
import { STANDARD, type StressState, surroundingsIn } from "./stress_states";

const RULES: readonly Rule[] = [
  nothingIsHidden,
  onlyTheConversationScrolls,
  nothingPinnedIsCutOff,
  placesReachBothEnds,
  dimmingRunsPastBothEnds,
  menusTabIsInPlace,
  sessionsEndIsInPlace,
  inviteCodeCanBeRead,
];

// Everything wrong with how the Screen open on `page` in `state` is laid out, standing still.
export async function layoutFaults(page: Page, state: StressState): Promise<string[]> {
  const faults: string[] = [];
  for (const rule of RULES) {
    faults.push(...(await rule(page, state)));
  }
  return faults;
}

// Only the conversation scrolls, as the whole page, and a list of what people made, as they may make any number. At
// larger text anything too long for its screen may.
async function onlyTheConversationScrolls(page: Page, state: StressState) {
  if (state.textSize !== STANDARD.textSize) {
    return [];
  }
  return await page.evaluate(() => {
    const conversation = document.querySelector(".feed") === null ? null : document.documentElement;
    return window.reading
      .scrolling()
      .filter((element) => element !== conversation && !element.matches(".panel-leaf.open:has(.choice.made-name)"))
      .map((element) => {
        const what = element === document.documentElement ? "the page" : window.reading.classed(element);
        return `what isn't the conversation scrolls: ${what}, ${element.scrollHeight - element.clientHeight} px`;
      });
  });
}

// The Menu's tab, while the Menu is in, lies over no Voice's circle, and its arrow stands in its middle.
async function menusTabIsInPlace(page: Page) {
  const { arrowOff, overCircles } = await page.evaluate(() => {
    const boxOf = (selector: string) => document.querySelector(selector)?.getBoundingClientRect() ?? null;
    const [tab, arrow] = [boxOf(".menu-tab"), boxOf(".menu-tab .menu-arrow path")];
    if (tab === null || arrow === null) {
      return { arrowOff: 0, overCircles: 0 };
    }
    // Out, the tab lies over them by design.
    const isIn = document.querySelector('.menu-tab[aria-expanded="false"]') !== null;
    const circles = [...document.querySelectorAll(".circle")].map((circle) => circle.getBoundingClientRect().right);
    return {
      arrowOff: Math.max(
        Math.abs(tab.x + tab.width / 2 - arrow.x - arrow.width / 2),
        Math.abs(tab.y + tab.height / 2 - arrow.y - arrow.height / 2),
      ),
      overCircles: isIn ? Math.max(0, ...circles.map((right) => right - tab.left)) : 0,
    };
  });
  return [
    // The owner saw it off by less than a pixel.
    ...over(arrowOff, ROUNDING, "the arrow is off the middle of the Menu's tab"),
    ...over(overCircles, 0, "the Menu's tab lies over the circles"),
  ];
}

// How far up from the page's bottom, or the home bar's safe area, the end of a session rests, in CSS pixels, as the
// design has it.
const RESTS_AT = { "iPhone SE": 14, "iPhone 15 Pro": 24 } as const satisfies Record<StressState["phone"], number>;

// A session opens at its end, resting its margin above the page's bottom; one too short to scroll may end higher. The
// Bubble that says the session ended fits whole at the default text size.
async function sessionsEndIsInPlace(page: Page, state: StressState) {
  const session = await page.evaluate(() => {
    const boxOf = (selector: string) => document.querySelector(selector)?.getBoundingClientRect() ?? null;
    // The last thing said, or the invitation, before anything is.
    const last = boxOf(".session .below-invitation > :last-child") ?? boxOf(".session > :first-child");
    return last === null || window.reading.openOver() !== null
      ? null
      : { bottom: last.bottom, long: scrollY > 0, endedTop: boxOf(".ended-slot")?.top ?? 0 };
  });
  if (session === null) {
    return [];
  }
  const { height, safeBottom } = surroundingsIn(state);
  const tooLow = RESTS_AT[state.phone] - (height - safeBottom - session.bottom);
  return [
    ...over(session.long ? Math.abs(tooLow) : tooLow, 1, "the session's end rests off its place"),
    ...(state.textSize === STANDARD.textSize
      ? over(-session.endedTop, 0, "the Bubble that says the session ended doesn't fit whole")
      : []),
  ];
}

// The session's Invite link, as every Scene's session gives it.
const INVITE_LINK = "https://voicewell.test/#key=dGhlIHNjcmlwdGVkIEd1ZXN0IGtleSwg";

declare global {
  interface Window {
    /** What reads a QR code, once inviteCodeCanBeRead has added its script. */
    readonly jsQR: typeof jsQR;
  }
}

// The Invite link's QR code, where one shows whole, reads as a phone's camera would read it.
async function inviteCodeCanBeRead(page: Page) {
  const clip = await page.evaluate(() => {
    const code = [...document.querySelectorAll('[aria-label="QR code of the Invite link"]')].find(window.reading.live);
    // Until the page knows the link, the code is a blank square.
    if (code === undefined || (code.querySelector("path")?.getAttribute("d") ?? "") === "") {
      return null;
    }
    const { x, y, width, height } = code.getBoundingClientRect();
    // With the room around it a camera sees, so what crowds it can spoil the reading, as it would a camera's.
    const room = width / 8;
    return y < 0 || y + height > innerHeight
      ? null
      : { x: Math.max(0, x - room), y: Math.max(0, y - room), width: width + 2 * room, height: height + 2 * room };
  });
  if (clip === null) {
    return [];
  }
  const picture = await page.screenshot({ clip });
  await page.addScriptTag({ path: "node_modules/jsqr/dist/jsQR.js" });
  const read = await page.evaluate(async (png) => {
    const { data, width, height } = await window.reading.coloursOf(png);
    return window.jsQR(data, width, height)?.data ?? "nothing";
  }, picture.toString("base64"));
  return read === INVITE_LINK ? [] : [`the QR code reads as ${read}`];
}
