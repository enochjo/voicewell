// What a page standing on a Screen shows, as the pure piece says and as drawn: what tells it from every other Screen, and
// each control a finger can tap.

import type { Page } from "playwright";
import type { TryPage } from "../../scripted/src/try";
import { type Box, givenEveryPage, type Point } from "./phone";

// The most a control's reach is measured to, in CSS pixels from its middle: past the most any test asks of it.
const MOST_REACH = 40;

// What a page shows: as the pure piece says, the place kind, the sign-in's and what is open; and as drawn, the
// place's own look, whether the menu's button sits high, so the menu grows down, each pop-up open by its title, each
// control unfolded, what each text field holds, each control a finger can tap, by its place among those shown, and
// each run of words.
export interface Look {
  readonly showing: NonNullable<ReturnType<TryPage["showing"]>>;
  readonly main: string;
  readonly menuHigh: boolean;
  readonly popUps: readonly string[];
  readonly unfolded: readonly string[];
  readonly fields: readonly string[];
  readonly controls: readonly { readonly at: number; readonly name: string; readonly reach: number }[];
  readonly words: readonly { readonly words: string; readonly control: string | null }[];
}
// What tells one place, menu page or pop-up from another, all `look` shows but its controls, fields and words: a menu
// page by itself, as it covers the place; the menu's rows by the place, grown up or down.
export const keyOf = ({ showing, main, menuHigh, popUps, unfolded }: Look) =>
  [
    ...(["closed", "rows", "group", "new_group", "place_language"].includes(showing.popUp)
      ? [showing.place, main]
      : []),
    showing.signIn,
    showing.popUp === "rows" && menuHigh ? "rows grown down" : showing.popUp,
    popUps.join(" + "),
    unfolded.join(" + "),
  ].join(" | ");

// The point on `page` to tap to reach the control named `name`; null if none is shown.
export async function controlAt(page: Page, name: string): Promise<Point | null> {
  return await page.evaluate((name) => {
    const tapping = window as unknown as Tapping;
    const control = tapping.controlsShown(0).find((each) => each.name === name);
    return control === undefined ? null : tapping.pointOn(control.at);
  }, name);
}

// The point on `page` to tap to reach the control in place `at` among those shown, once scrolled to; null if none is.
export const pointOn = async (page: Page, at: number): Promise<Point | null> =>
  await page.evaluate((at) => (window as unknown as Tapping).pointOn(at), at);

// The box of the control named `name` on `page` that takes a drag itself, so nothing scrolls; null where none does.
export const draggedBox = async (page: Page, name: string): Promise<Box | null> =>
  await page.evaluate((name) => {
    const tapping = window as unknown as Tapping;
    const control = tapping.dragged().find((each) => each.name === name);
    return control === undefined ? null : tapping.boxOf(control.at);
  }, name);

// What `page` shows, as the pure piece says and as drawn.
export async function looked(page: Page): Promise<Look> {
  return await page.evaluate(
    ({ most }) => {
      const titleOf = (dialog: Element) =>
        document.getElementById(dialog.getAttribute("aria-labelledby") ?? "")?.textContent?.trim() ?? "";
      const live = (element: Element) =>
        element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true });
      const showing = (window as unknown as TryPage).showing();
      if (showing === null) {
        throw new Error("The page is drawn before it is looked at");
      }
      const tapping = window as unknown as Tapping;
      return {
        showing,
        main: document.querySelector("#page > main")?.className ?? "",
        menuHigh: (document.querySelector(".menu-button")?.getBoundingClientRect().top ?? 0) < innerHeight / 2,
        popUps: [...document.querySelectorAll('[role="dialog"][aria-modal="true"]')].filter(live).map(titleOf),
        unfolded: [...document.querySelectorAll('[aria-expanded="true"]')]
          .filter(live)
          .map((control) => control.getAttribute("aria-label") ?? control.textContent?.trim() ?? ""),
        fields: [...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input, textarea")]
          .filter(live)
          .map((field) => field.value),
        controls: tapping.controlsShown(most),
        words: tapping.wordsShown(),
      };
    },
    { most: MOST_REACH },
  );
}

// What a check is given on the page's window to find the controls a finger can tap.
interface Tapping {
  // Each control a finger can tap, by its place among the controls shown, by name, and its reach up to `most`: those
  // shown and not put away, in the page's order, that a finger reaches uncovered once scrolled to.
  controlsShown(most: number): { readonly at: number; readonly name: string; readonly reach: number }[];
  // Scrolls the control in place `at` among those shown into view, and gives the point on it to tap; null if none is.
  pointOn(at: number): Point | null;
  // Each control shown that takes a drag itself, so nothing scrolls, by its place among those shown and name.
  dragged(): { readonly at: number; readonly name: string }[];
  // The box of the control in place `at` among those shown; null if none is.
  boxOf(at: number): Box | null;
  // Each run of words shown, with the control a tap on its middle reaches, by name, if any.
  wordsShown(): Look["words"];
}

// Run in the page before its own script: what a check finds the controls a finger can tap with.
function tappingGiven(): void {
  const CONTROLS = "button, a[href], input, [role=button]";
  const nameOf = (control: Element | null) => {
    const words = control?.getAttribute("aria-label") ?? (control as HTMLElement | null)?.innerText ?? "the page";
    return words.replace(/\s+/g, " ").trim().slice(0, 40);
  };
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
  const reaches = (point: { x: number; y: number }, control: Element) =>
    onScreen(point) && document.elementFromPoint(point.x, point.y)?.closest(CONTROLS) === control;
  const tappedAt = (control: Element) => {
    control.scrollIntoView({ block: "nearest" });
    return pointsOn(control.getBoundingClientRect()).find((point) => reaches(point, control)) ?? null;
  };
  // The half-side of the largest square centred on `control` a tap anywhere in reaches it, by its corners and the
  // middles of its sides, up to `most`.
  const reachOf = (control: Element, most: number) => {
    const box = control.getBoundingClientRect();
    const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
    let reach = 0;
    while (
      reach < most &&
      [-1, 0, 1].every((across) =>
        [-1, 0, 1].every((down) => reaches({ x: x + across * (reach + 1), y: y + down * (reach + 1) }, control)),
      )
    ) {
      reach++;
    }
    return reach;
  };
  const shown = () =>
    [...document.querySelectorAll(CONTROLS)].filter((control) => {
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
    controlsShown: (most) =>
      shown().flatMap((control, place) =>
        tappedAt(control) === null ? [] : [{ at: place, name: nameOf(control), reach: reachOf(control, most) }],
      ),
    pointOn: (at) => {
      const control = shown()[at];
      return control === undefined ? null : tappedAt(control);
    },
    dragged: () =>
      shown().flatMap((control, place) => {
        const box = control.getBoundingClientRect();
        const coversTheScreen = box.left <= 0 && box.top <= 0 && box.right >= innerWidth && box.bottom >= innerHeight;
        return getComputedStyle(control).touchAction === "none" && !coversTheScreen
          ? [{ at: place, name: nameOf(control) }]
          : [];
      }),
    boxOf: (at) => {
      const box = shown()[at]?.getBoundingClientRect();
      return box === undefined ? null : { x: box.x, y: box.y, width: box.width, height: box.height };
    },
    wordsShown: () => {
      const runs: { words: string; control: string | null }[] = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) {
        const words = text.textContent?.replace(/\s+/g, " ").trim() ?? "";
        const holder = text.parentElement;
        if (words === "" || holder === null || holder.closest("[inert]") !== null || !holder.checkVisibility()) {
          continue;
        }
        const range = document.createRange();
        range.selectNodeContents(text);
        const box = range.getBoundingClientRect();
        const middle = { x: box.left + box.width / 2, y: box.top + box.height / 2 };
        const control = onScreen(middle) ? document.elementFromPoint(middle.x, middle.y)?.closest(CONTROLS) : null;
        runs.push({ words: words.slice(0, 60), control: control == null ? null : nameOf(control) });
      }
      return runs;
    },
  };
  Object.assign(window, tapping);
}
givenEveryPage(tappingGiven);
