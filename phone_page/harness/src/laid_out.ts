// Screens opened directly on every phone size, one after another on one page a state: what the menu's button lies
// over where it first sits, what the session's foot hides, where a pop-up's words end, and where the QR code sits.
// Nothing is pictured.

import { SCENES } from "../../scripted/src/scenes";
import { directly } from "./opening";
import { eachAtOnce, FIGURES, keptClosed, onPage, type State, settled } from "./phone";
import { scrolledTo } from "./views";

/** @public One Screen as it opens in one state: what the menu's button, or its strip, hides where it first sits, there
 * and scrolled halfway; the feed's words behind the session's foot, scrolled to the end; the words a pop-up's end cuts,
 * and whether that shows there is more, null where all shows; the buttons running out of the waiting card; how far,
 * in CSS pixels, the QR code is from its card's middle, null without one; and the colour schemes the page says it has. */
export interface LaidOut {
  readonly name: string;
  readonly state: string;
  readonly underTheMenu: readonly string[];
  readonly behindTheFoot: readonly string[];
  readonly cutAtTheEnd: readonly string[];
  readonly moreShown: boolean | null;
  readonly outOfTheCard: readonly string[];
  readonly codeOffCentre: number | null;
  readonly colourScheme: string;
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
      for (const { name, menuPlace } of scenes) {
        gestures.splice(0, gestures.length, `open ${name}`);
        await directly(page, name);
        await settled(page);
        const laid = await page.evaluate(laidOutNow);
        const under = new Set(menuPlace === null ? await page.evaluate(underTheMenu) : []);
        if (menuPlace === null && (await page.evaluate(scrolledTo, "middle" as const))) {
          await settled(page);
          for (const each of await page.evaluate(underTheMenu)) {
            under.add(`${each}, scrolled halfway`);
          }
        }
        await page.evaluate(scrolledTo, "bottom" as const);
        await settled(page);
        const behindTheFoot = await page.evaluate(behindTheFootNow);
        all.push({ name, state: state.name, underTheMenu: [...under], behindTheFoot, ...laid });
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

// Run in the page: each control, and each run of words, under the menu's button; none while a pop-up is open, as the
// button is then behind it or is its ✕.
function underTheMenu(): string[] {
  const button = document.querySelector(".menu-button");
  if (button === null || button.closest("[inert]") !== null || button.getAttribute("aria-expanded") === "true") {
    return [];
  }
  const { left, top, width } = button.getBoundingClientRect();
  const radius = width / 2;
  const found = new Set<string>();
  // The strip is drawn over the foot, and takes its taps, so any of it in the strip or below the screen is hidden, under
  // the button or not.
  const foot = document.querySelector(".session-foot-item > :last-child");
  const strip = getComputedStyle(document.querySelector("#page") as Element, "::after").height;
  if (foot !== null && foot.getBoundingClientRect().bottom > innerHeight - Number.parseFloat(strip) + 1) {
    found.add(`"${foot.textContent}"`);
  }
  // Points two CSS pixels apart over the round button.
  for (let y = -radius; y <= radius; y += 2) {
    for (let x = -radius; x <= radius; x += 2) {
      const at = { x: left + radius + x, y: top + radius + y };
      const under = document.elementsFromPoint(at.x, at.y).find((element) => !button.contains(element));
      if (Math.hypot(x, y) > radius || under === undefined) {
        continue;
      }
      const control = under.closest("button, input, .list-row, svg");
      const words = [...under.childNodes].find((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return (
          node.nodeType === Node.TEXT_NODE &&
          [...range.getClientRects()].some(
            (line) => at.x >= line.left && at.x <= line.right && at.y >= line.top && at.y <= line.bottom,
          )
        );
      });
      if (control !== null || words !== undefined) {
        found.add(`"${(control ?? words)?.textContent?.trim().slice(0, 60) || under.getAttribute("class")}"`);
      }
    }
  }
  return [...found];
}

// Run in the page: each run of the feed's words the session's foot lies over.
function behindTheFootNow(): string[] {
  const foot = document.querySelector(".session-foot-item");
  if (foot === null) {
    return [];
  }
  const top = foot.firstElementChild?.getBoundingClientRect().top ?? 0;
  const { bottom } = foot.getBoundingClientRect();
  const behind = new Set<string>();
  const walker = document.createTreeWalker(document.querySelector(".feed") as Element, NodeFilter.SHOW_TEXT);
  for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) {
    const range = document.createRange();
    range.selectNodeContents(text);
    if ([...range.getClientRects()].some((line) => line.bottom > top + 1 && line.top < bottom - 1)) {
      behind.add(`"${text.textContent?.trim().slice(0, 60)}"`);
    }
  }
  return [...behind];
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
