// Screens opened directly on every phone size, one after another on one page a state: what is hidden, how the
// session holds its reader's place as its connection changes, where a pop-up's words end, and where the QR code sits.
// Nothing is pictured.

import type { Page } from "playwright";
import { SCENES } from "../../scripted/src/scenes";
import { finger } from "./filming";
import { hidden } from "./hidden";
import { directly } from "./opening";
import {
  coveringIn,
  eachAtOnce,
  FIGURES,
  keptClosed,
  keyboardRaised,
  onPage,
  SETTLING_STEP,
  type State,
  settled,
  steppedUntil,
} from "./phone";
import { LONGEST_WAIT } from "./screens";

/** @public One Screen as it opens in one state, or with the keyboard then up where it has a text field: the words and controls hidden however it is
 * scrolled, and by what; the session, waited on for the World; the words a pop-up's end cuts, and whether that shows there is more, null where all shows; the buttons running out of the waiting card; how far,
 * in CSS pixels, the QR code is from its card's middle, null without one; and the colour schemes the page says it has. */
export interface LaidOut {
  readonly name: string;
  readonly state: string;
  readonly hidden: readonly string[];
  readonly session: readonly SessionMoment[];
  readonly cutAtTheEnd: readonly string[];
  readonly moreShown: boolean | null;
  readonly outOfTheCard: readonly string[];
  readonly codeOffCentre: number | null;
  readonly colourScheme: string;
}

/** @public The session on a Screen with nothing open over it, standing still: as it opens, or once the World has moved
 * it so many `times`; `read` at its end or scrolled up. How far, in CSS pixels, its newest Bubble reaches under its foot;
 * the words of its foot in view, each line and button, and those not wholly in view; and how far it has `moved` under a
 * reader since it opened. */
export interface SessionMoment {
  readonly times: number;
  readonly read: "at its end" | "scrolled up";
  readonly newestUnder: number;
  readonly foot: readonly string[];
  readonly outOfView: readonly string[];
  readonly moved: number;
}

// How each of `screens` is laid out, by name, opened directly in each of `states`, with the usual and the longest figures.
export async function screensLaidOut(
  screens: readonly string[],
  states: readonly State[],
): Promise<ReadonlyMap<string, readonly LaidOut[]>> {
  const named = screens.flatMap((screen) => [screen, `${screen}${FIGURES.longest.sceneEnding}`]);
  const scenes = SCENES.filter(({ name }) => named.includes(name));
  const measured = await eachAtOnce(states, (state) =>
    onPage({ ...state, pixels: 1 }, "Screens in turn", async (page, gestures) => {
      const all: LaidOut[] = [];
      for (const { name } of scenes) {
        gestures.splice(0, gestures.length, `open ${name}`);
        await directly(page, name);
        await settled(page);
        const measuredIn = async (its: State) => ({
          name,
          state: its.name,
          hidden: await page.evaluate(hidden, coveringIn(its)),
          ...(await page.evaluate(laidOutNow)),
        });
        const opened = await measuredIn(state);
        if ((await page.getByRole("textbox").count()) > 0) {
          const typing = { ...state, name: `${state.name}, keyboard up`, keyboard: true };
          await keyboardRaised(page, typing);
          all.push({ ...(await measuredIn(typing)), session: [] });
        }
        all.push({ ...opened, session: await sessionWaitedOn(page, name) });
      }
      return all;
    }),
  );
  await keptClosed();
  const all = measured.flat();
  return new Map(
    screens.map((screen) => [
      screen,
      all.filter(({ name }) => [screen, `${screen}${FIGURES.longest.sceneEnding}`].includes(name)),
    ]),
  );
}

// The session on `name`, opened again and waited on for the World for as long as it moves anything, read at its end, then
// again scrolled up, where it is long enough; none off the session, or with something open over it, which holds it still.
async function sessionWaitedOn(page: Page, name: string): Promise<SessionMoment[]> {
  const moments: SessionMoment[] = [];
  for (const read of ["at its end", "scrolled up"] as const) {
    await directly(page, name);
    await settled(page);
    if (read === "scrolled up") {
      const { width, height } = page.viewportSize() ?? { width: 0, height: 0 };
      await finger.swipe(page, { x: width / 2, y: height / 4 }, { x: width / 2, y: height / 2 });
      await settled(page);
    }
    const opened = await page.evaluate(sessionNow);
    if (opened === null || (read === "scrolled up" && opened.newestUnder < WELL_AWAY)) {
      break;
    }
    const { top, ...first } = opened;
    moments.push({ times: 0, read, ...first, moved: 0 });
    for (let times = 1; await steppedUntil(page, "moving", LONGEST_WAIT, SETTLING_STEP); times++) {
      await settled(page);
      const now = await page.evaluate(sessionNow);
      if (now === null) {
        break;
      }
      const { top: topNow, ...then } = now;
      moments.push({ times, read, ...then, moved: Math.abs(topNow - top) });
    }
  }
  return moments;
}
// How far under the foot the newest Bubble reaches, in CSS pixels, once a reader has surely scrolled up to reread; guessed.
const WELL_AWAY = 100;

// Run in the page: where the session's feed starts, how far its newest Bubble reaches under its foot, and its foot's words
// in view and out of it; null off the session, or where something is open over it.
function sessionNow(): (Pick<SessionMoment, "newestUnder" | "foot" | "outOfView"> & { readonly top: number }) | null {
  const feed = document.querySelector(".feed");
  const newest = [...document.querySelectorAll(".feed .bubble")].at(-1)?.getBoundingClientRect();
  const foot = document.querySelector(".session > .place-foot");
  const over = document.querySelector('[aria-modal="true"]');
  if (feed === null || foot === null || over !== null) {
    return null;
  }
  const said = [...foot.querySelectorAll("p, button")].map((each) => {
    const { top, bottom } = each.getBoundingClientRect();
    return { words: each.textContent ?? "", inView: top >= 0 && bottom <= innerHeight };
  });
  return {
    top: feed.getBoundingClientRect().top,
    newestUnder: Math.max(0, (newest?.bottom ?? 0) - foot.getBoundingClientRect().top),
    foot: said.filter(({ inView }) => inView).map(({ words }) => words),
    outOfView: said.filter(({ inView }) => !inView).map(({ words }) => words),
  };
}

// Run in the page: what LaidOut says of the pop-up on top, the QR code and the colour scheme.
function laidOutNow(): Pick<LaidOut, "cutAtTheEnd" | "moreShown" | "outOfTheCard" | "codeOffCentre" | "colourScheme"> {
  const scrolls = [...document.querySelectorAll<HTMLElement>(".pop-up-inner")].at(-1);
  const cut = new Set<string>();
  let moreShown: boolean | null = null;
  if (scrolls !== undefined && scrolls.scrollHeight - scrolls.clientHeight - scrolls.scrollTop > 1) {
    moreShown = getComputedStyle(scrolls).maskImage !== "none";
    const end = scrolls.getBoundingClientRect().bottom;
    const walker = document.createTreeWalker(scrolls, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) {
      const range = document.createRange();
      range.selectNodeContents(text);
      if ([...range.getClientRects()].some((line) => line.top < end - 1 && line.bottom > end + 1)) {
        cut.add(`"${text.textContent?.trim().slice(0, 60)}"`);
      }
    }
  }
  const code = [...document.querySelectorAll('[aria-label="QR code of the Invite link"] path')].find(
    (path) => (path.getAttribute("d") ?? "") !== "" && path.checkVisibility({ opacityProperty: true }),
  );
  const middle = (element: Element) => {
    const { left, width } = element.getBoundingClientRect();
    return left + width / 2;
  };
  const card = code?.closest(".waiting-card, .pop-up");
  return {
    cutAtTheEnd: [...cut],
    moreShown,
    outOfTheCard: [...document.querySelectorAll(".waiting-card:not([data-ready=true]) button")]
      .filter((button) => {
        const surface = button.closest(".waiting-card")?.getBoundingClientRect();
        return surface !== undefined && button.getBoundingClientRect().bottom > surface.bottom + 1;
      })
      .map((button) => `"${button.textContent}"`),
    codeOffCentre: code && card ? Math.abs(middle(code) - middle(card)) : null,
    colourScheme: getComputedStyle(document.documentElement).colorScheme,
  };
}
