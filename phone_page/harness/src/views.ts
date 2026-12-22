// What one view of a place shows, read in the page as drawn: words cut off, words and controls under what covers the
// screen, controls reachable behind a pop-up, a Bubble's divider, how the page overscrolls, and the QR code's room.

import type { Page } from "playwright";
import { type Box, type Covering, coveringIn, type Figures, type State } from "./phone";

/** What one view shows: words cut off, and by what; words or controls on the notch, home bar or under the keyboard;
 * controls reachable behind the top pop-up; the page's overscroll-behavior-y; the QR code, where measured; and the
 * `divider`, how far the first Bubble's most different row between words and words heard, across over half its width,
 * differs from its surface in a colour channel out of 255, null where no such Bubble shows uncovered. */
export interface ViewShown {
  readonly cut: readonly string[];
  readonly covered: readonly string[];
  readonly reachable: readonly string[];
  readonly divider: number | null;
  readonly overscroll: string;
  readonly code: CodeShown | null;
}

// What the view drawn on `page` in `state` shows, the QR code measured only as the place `opens`, unscrolled.
export async function viewShown(page: Page, state: State, opens: boolean): Promise<ViewShown> {
  return {
    covered: await page.evaluate(covered, coveringIn(state)),
    cut: await page.evaluate(cutOff),
    reachable: await page.evaluate(reachableBehind),
    divider: await dividerFound(page, state.figures),
    overscroll: await page.evaluate(() => getComputedStyle(document.documentElement).overscrollBehaviorY),
    code: state.codeMeasured && opens ? await codeShown(page) : null,
  };
}

/** @public The QR code as drawn in one view: its box on the page, quiet space and all, as it draws its own, on a screen
 * `screenWidth` wide; what is drawn within that space besides the code; and every button wholly shown, by its words. */
export interface CodeShown {
  readonly box: Box;
  readonly screenWidth: number;
  readonly inQuietSpace: readonly string[];
  readonly whollyShown: readonly string[];
}

// The QR code of the Invite link as drawn on `page`; null where it doesn't show.
async function codeShown(page: Page): Promise<CodeShown | null> {
  const box = await page.evaluate(() => {
    // Until the page knows the link, the code is a blank square.
    const code = document.querySelector('[aria-label="QR code of the Invite link"]');
    if (
      code === null ||
      code.closest("[inert]") !== null ||
      !code.checkVisibility({ opacityProperty: true }) ||
      (code.querySelector("path")?.getAttribute("d") ?? "") === ""
    ) {
      return null;
    }
    // The code is drawn square, in the middle of its box.
    const at = code.getBoundingClientRect();
    const side = Math.min(at.width, at.height);
    return {
      x: at.x + (at.width - side) / 2,
      y: at.y + (at.height - side) / 2,
      width: side,
      height: side,
      screenWidth: innerWidth,
    };
  });
  if (box === null) {
    return null;
  }
  const { screenWidth, ...at } = box;
  return {
    box: at,
    screenWidth,
    inQuietSpace: await page.evaluate(coveringQuietZone, box),
    whollyShown: await page.evaluate(whollyShown),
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
  // Its squares are one long path, a second's work to look through at every point: looked past to the code's own box.
  const squares = code.querySelector("path");
  squares?.setAttribute("pointer-events", "none");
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
  squares?.removeAttribute("pointer-events");
  return [...found];
}

// Run in the page: the words of each button wholly shown as the page first draws it, the first of its words that
// can be reached: on the screen, and within the edges of what scrolls it.
function whollyShown(): string[] {
  const buttons = [...document.querySelectorAll("button")].filter((each) => each.closest("[inert]") === null);
  const labels = [...new Set(buttons.map((each) => each.textContent?.trim() ?? ""))];
  return labels.filter((label) => {
    const button = buttons.find((each) => (each.textContent?.trim() ?? "") === label);
    if (button === undefined) {
      return false;
    }
    const at = button.getBoundingClientRect();
    const within = (box: { left: number; top: number; right: number; bottom: number }) =>
      at.left >= box.left - 1 && at.top >= box.top - 1 && at.right <= box.right + 1 && at.bottom <= box.bottom + 1;
    if (!within({ left: 0, top: 0, right: innerWidth, bottom: innerHeight })) {
      return false;
    }
    for (let holder = button.parentElement; holder !== null; holder = holder.parentElement) {
      if (getComputedStyle(holder).overflowY !== "visible" && !within(holder.getBoundingClientRect())) {
        return false;
      }
    }
    return true;
  });
}

// Run in the page: draws what `covering` has over everything, the notch and home bar black, the keyboard grey, as
// the phone shows them; none takes it away. Nothing on the page can reach or find what is drawn.
export function coveringDrawn(covering: Covering | null): void {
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

// How far the first Bubble's line between its words and the same words heard beneath differs from the Bubble's own
// surface, as View has it; null where no such Bubble is shown on screen uncovered.
async function dividerFound(page: Page, figures: Figures): Promise<number | null> {
  // Where the words themselves are drawn, apart from any padding or border around them.
  const drawnAt = (element: Element) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    const { x, y, width, height } = range.getBoundingClientRect();
    return { x, y, width, height };
  };
  const said = page.getByText(figures.firstSaid, { exact: true });
  if ((await said.count()) < 2 || (await page.locator('[aria-modal="true"]').count()) > 0) {
    return null;
  }
  const [words, heard] = [await said.nth(0).evaluate(drawnAt), await said.nth(1).evaluate(drawnAt)];
  const screen = page.viewportSize();
  if (screen === null) {
    throw new Error("Every phone a view is drawn on has a screen size");
  }
  const top = words.y + words.height;
  if (top < 0 || heard.y > screen.height) {
    return null;
  }
  const picture = await page.screenshot({ clip: { x: heard.x, y: top, width: heard.width, height: heard.y - top } });
  return await page.evaluate(async (png) => {
    const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
    const canvas = new OffscreenCanvas(drawn.width, drawn.height);
    const look = canvas.getContext("2d");
    if (look === null) {
      throw new Error("A canvas always draws in 2D");
    }
    look.drawImage(drawn, 0, 0);
    const { data } = look.getImageData(0, 0, drawn.width, drawn.height);
    // How far a row differs from the band's first row, the Bubble's own surface, across more than half the row: a
    // line drawn across, not something floating over part of it.
    const width = drawn.width;
    const across = (row: number) => {
      const apart = Array.from({ length: width }, (_, column) => {
        const [at, above] = [(row * width + column) * 4, column * 4];
        return Math.max(
          ...[0, 1, 2].map((channel) => Math.abs((data[at + channel] ?? 0) - (data[above + channel] ?? 0))),
        );
      }).sort((one, other) => other - one);
      return apart[Math.floor(width / 2)] ?? 0;
    };
    return Math.max(0, ...Array.from({ length: drawn.height }, (_, row) => across(row)));
  }, picture.toString("base64"));
}

// Run in the page: scrolls what scrolls, an open pop-up's words before the page under it, to `to`; false when
// nothing scrolls.
export function scrolledTo(to: "middle" | "bottom"): boolean {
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
// button covers are laid_out.ts's.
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
