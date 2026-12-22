// Screens opened directly on every phone size, one after another on one page a state: what is hidden, how the
// session holds its reader's place as its connection changes, where a pop-up's words end, and where the QR code sits.
// Nothing is pictured.

import type { Page } from "playwright";
import { SCENES } from "../../scripted/src/scenes";
import { BLURS_SEEN, cutOff, type Named, type Pinned, stopsShort, type UpAndDown } from "./cut_off";
import { finger } from "./filming";
import { hidden } from "./hidden";
import { directly } from "./opening";
import {
  controlsChanged,
  coveringIn,
  eachAtOnce,
  FIGURES,
  keptClosed,
  keyboardRaised,
  onPage,
  pageOnScreen,
  SETTLING_STEP,
  type State,
  safeBottomIn,
  settled,
  steppedUntil,
} from "./phone";
import { LONGEST_WAIT } from "./screens";

/** @public One Screen as it opens in one state, or with the keyboard then up where it has a text field. Every distance is
 * in CSS pixels. */
export interface LaidOut {
  readonly name: string;
  readonly state: string;
  // The words and controls hidden however the Screen is scrolled, and by what.
  readonly hidden: readonly string[];
  // Where the words of each row on top start, from the page's left.
  readonly rows: readonly { readonly words: string; readonly left: number }[];
  // The session, waited on for the World; none with the keyboard up.
  readonly session: readonly SessionMoment[];
  // The words a pop-up's end cuts, and whether it shows that there is more; null where all shows.
  readonly cutAtTheEnd: readonly string[];
  readonly moreShown: boolean | null;
  // The buttons running out of the waiting card.
  readonly outOfTheCard: readonly string[];
  // How far the QR code is from its card's middle; null without one.
  readonly codeOffCentre: number | null;
  // How far the note furthest off is from the middle of the Bubbles' column; null without one.
  readonly noteOffCentre: number | null;
  // The colour schemes the page says it has.
  readonly colourScheme: string;
  readonly sits: Sits;
}

/** @public Where what could end in a visible cut sits, down the phone's screen. */
export interface Sits {
  readonly page: UpAndDown;
  // The pop-up on top; null with none.
  readonly popUp: UpAndDown | null;
  // All that is pinned to the screen.
  readonly pinned: readonly Pinned[];
  // Each box the place scrolls inside, rather than with the page.
  readonly boxes: readonly Named[];
  // How far short of each end of the page the place stops, once scrolled partway; null where it can't be.
  readonly stopsShort: { readonly top: number | null; readonly bottom: number | null };
}

/** @public The session on a Screen with nothing open over it, standing still. Every distance is in CSS pixels. */
export interface SessionMoment {
  // How many times the World has moved it since it opened.
  readonly times: number;
  readonly read: "at its end" | "scrolled up";
  // Safari's controls, as they were when it opened; then shown where they were shrunk, or shrunk; then as before.
  readonly controls: "as opened" | "changed" | "changed back";
  // Whether it is scrolled at all.
  readonly long: boolean;
  // How far its newest words end above its foot, or, saying nothing there, above the page's bottom or the home bar's safe area.
  readonly newestAbove: number;
  // The words of its foot in view, and those not wholly so.
  readonly foot: readonly string[];
  readonly outOfView: readonly string[];
  // How far it has moved under a reader since it opened, or as the controls changed; not as a page that now shows more of
  // itself runs out below, which no page can help.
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
          sits: await sitting(page, its),
        });
        const opened = await measuredIn(state);
        if ((await page.getByRole("textbox").count()) > 0) {
          const typing = { ...state, name: `${state.name}, keyboard up`, keyboard: true };
          await keyboardRaised(page, typing);
          all.push({ ...(await measuredIn(typing)), session: [] });
        }
        all.push({ ...opened, session: await sessionWaitedOn(page, name, state) });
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

// Where the page open on `page` in `state`, and what may be cut off on it, sit down the phone's screen.
async function sitting(page: Page, state: State): Promise<Sits> {
  const shown = pageOnScreen(state);
  const popUp = await page.evaluate(() => {
    const box = [...document.querySelectorAll(".pop-up")].at(-1)?.getBoundingClientRect();
    return box === undefined ? null : { top: box.top, bottom: box.bottom };
  });
  const { pinned, boxes } = await page.evaluate(cutOff, BLURS_SEEN);
  const onScreen = <Down extends UpAndDown>(sits: Down): Down => ({
    ...sits,
    top: shown.top + sits.top,
    bottom: shown.top + sits.bottom,
  });
  return {
    page: shown,
    popUp: popUp && onScreen(popUp),
    pinned: pinned.map(({ shadow, ...each }) => ({ ...onScreen(each), shadow: shadow && onScreen(shadow) })),
    boxes: boxes.map(onScreen),
    stopsShort: await page.evaluate(stopsShort),
  };
}

// The session on `name`, opened again and waited on for the World for as long as it moves anything, read at its end, then
// again scrolled up, where it is long enough; none off the session, or with something open over it, which holds it still.
async function sessionWaitedOn(page: Page, name: string, state: State): Promise<SessionMoment[]> {
  const moments: SessionMoment[] = [];
  for (const read of ["at its end", "scrolled up"] as const) {
    await directly(page, name);
    await settled(page);
    if (read === "scrolled up") {
      const { width, height } = page.viewportSize() ?? { width: 0, height: 0 };
      await finger.swipe(page, { x: width / 2, y: height / 4 }, { x: width / 2, y: height / 2 });
      await settled(page);
    }
    const opened = await page.evaluate(sessionNow, safeBottomIn(state));
    if (opened === null || (read === "scrolled up" && opened.newestAbove > -WELL_AWAY)) {
      break;
    }
    const { top, most: _, ...first } = opened;
    let from = top;
    moments.push({ times: 0, read, controls: "as opened", ...first, moved: 0 });
    let times = 0;
    const lookedAgain = async (controls: SessionMoment["controls"], its: State) => {
      const now = await page.evaluate(sessionNow, safeBottomIn(its));
      if (now !== null) {
        const { top: topNow, most, ...then } = now;
        const held = controls === "as opened" ? top : Math.max(from, -most);
        moments.push({ times, read, controls, ...then, moved: Math.abs(topNow - held) });
        from = topNow;
      }
      return now !== null;
    };
    while (await steppedUntil(page, "moving", LONGEST_WAIT, SETTLING_STEP)) {
      await settled(page);
      times += 1;
      if (!(await lookedAgain("as opened", state))) {
        break;
      }
    }
    const turned: State = { ...state, toolbar: state.toolbar === "shown" ? "collapsed" : "shown" };
    await controlsChanged(page, turned);
    await lookedAgain("changed", turned);
    await controlsChanged(page, state);
    await lookedAgain("changed back", state);
  }
  return moments;
}
// How far under the page's bottom, or what it says there, the newest words end, in CSS pixels, once a reader has surely scrolled up to reread; guessed.
const WELL_AWAY = 100;

// Run in the page, whose safe area at the bottom is `safeBottom` tall: where the session's feed starts, and what
// SessionMoment says of it, and the most the page scrolls; null off the session, or where something is open over it.
function sessionNow(
  safeBottom: number,
): (Omit<SessionMoment, "times" | "read" | "controls" | "moved"> & Record<"top" | "most", number>) | null {
  const session = document.querySelector(".session");
  const feed = document.querySelector(".feed");
  const newest = [...document.querySelectorAll(".feed > li")].at(-1)?.getBoundingClientRect();
  const foot = document.querySelector(".session > .place-foot");
  const over = document.querySelector('[aria-modal="true"]');
  if (session === null || feed === null || foot === null || over !== null) {
    return null;
  }
  const said = [...foot.querySelectorAll("p, button")].map((each) => {
    const { top, bottom } = each.getBoundingClientRect();
    return { words: each.textContent ?? "", inView: top >= 0 && bottom <= innerHeight };
  });
  const ends = foot.firstElementChild?.getBoundingClientRect().top ?? innerHeight - safeBottom;
  return {
    top: session.getBoundingClientRect().top,
    most: document.documentElement.scrollHeight - innerHeight,
    long: scrollY > 0,
    newestAbove: ends - (newest?.bottom ?? 0),
    foot: said.filter(({ inView }) => inView).map(({ words }) => words),
    outOfView: said.filter(({ inView }) => !inView).map(({ words }) => words),
  };
}

// Run in the page: what LaidOut says of the rows, the pop-up on top, the QR code and the colour scheme.
function laidOutNow(): Pick<
  LaidOut,
  "rows" | "cutAtTheEnd" | "moreShown" | "outOfTheCard" | "codeOffCentre" | "noteOffCentre" | "colourScheme"
> {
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
  const middle = (element: Element | Range) => {
    const { left, width } = element.getBoundingClientRect();
    return left + width / 2;
  };
  const card = code?.closest(".waiting-card, .pop-up");
  const column = document.querySelector(".feed-column");
  const notesOff = [...document.querySelectorAll(".note")].map((note) => {
    const words = document.createRange();
    words.selectNodeContents(note);
    return column === null ? 0 : Math.abs(middle(words) - middle(column));
  });
  const onTop = [...document.querySelectorAll(".pop-up")].at(-1) ?? document;
  return {
    rows: [...onTop.querySelectorAll(".list-row-label")].map((label) => ({
      words: label.textContent ?? "",
      left: label.getBoundingClientRect().left,
    })),
    cutAtTheEnd: [...cut],
    moreShown,
    outOfTheCard: [...document.querySelectorAll(".waiting-card:not([data-ready=true]) button")]
      .filter((button) => {
        const surface = button.closest(".waiting-card")?.getBoundingClientRect();
        return surface !== undefined && button.getBoundingClientRect().bottom > surface.bottom + 1;
      })
      .map((button) => `"${button.textContent}"`),
    codeOffCentre: code && card ? Math.abs(middle(code) - middle(card)) : null,
    noteOffCentre: notesOff.length > 0 ? Math.max(...notesOff) : null,
    colourScheme: getComputedStyle(document.documentElement).colorScheme,
  };
}
