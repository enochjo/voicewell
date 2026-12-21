// Exploring: each Scene opened, then every control shown tapped, a level at a time, a few taps deep, each tap filmed;
// what each place reached shows, as the pure piece says and as drawn; and what else a finger finds at a Scene's
// opening: the Scene picker, waiting for the World, and dragging what drags to the screen's corners.

import type { Page } from "playwright";
import type { MenuPage, Place } from "../../page/src/pure_piece";
import { SCENES } from "../../scripted/src/scenes";
import type { TryPage } from "../../scripted/src/try";
import { scenesExplored } from "./drawing_files";
import { type Filming, filmed, filmedFromNow, filmName, finger, isFilmed, type MotionReport } from "./filming";
import {
  type Box,
  eachAtOnce,
  FIGURES,
  FILMED,
  givenEveryPage,
  keptClosed,
  NO_SCENE,
  onPage,
  type Point,
  settled,
  steppedUntil,
  tryPage,
} from "./phone";

// How many taps deep exploring goes from each Scene's opening.
const DEPTH = 4;
// The longest, in seconds of the page's time, a Scene's opening is waited on for the World to set something moving;
// longer than any Scene's World takes to answer.
const LONGEST_WAIT = 5;
// The most a control's reach is measured to, in CSS pixels from its middle: past the most any test asks of it.
const MOST_REACH = 40;

/** @public A place, menu page or pop-up reached by a Scene then taps, each a control by its place among those shown,
 * named by the Scene and taps, with its film; its place and menu, as the pure piece says; and as drawn, each pop-up by
 * title, each field's words, each control a finger can tap, with its reach, the half-side of the largest square centred
 * on it a tap anywhere in reaches it, and each run of words, with the control a tap on its middle reaches. */
export interface Reached {
  readonly name: string;
  readonly scene: string;
  readonly taps: readonly number[];
  readonly film: string;
  readonly place: Place["kind"];
  readonly menu: MenuPage | "closed" | "rows";
  readonly popUps: readonly string[];
  readonly fields: readonly string[];
  readonly controls: readonly { readonly name: string; readonly reach: number }[];
  readonly words: readonly { readonly words: string; readonly control: string | null }[];
}

/** @public The try page opened on no Scene: every Scene its picker offers, by name; the one tapped; the Scene the page
 * then opened; and the controls it shows once still. */
export interface Picker {
  readonly offered: readonly string[];
  readonly picked: string;
  readonly opened: string | null;
  readonly shows: readonly string[];
}

/** @public Where a control that takes a drag itself sits once dragged from a Scene's opening to a corner of the screen,
 * one corner after another, standing still after each. */
export interface Docked {
  readonly scene: string;
  readonly control: string;
  readonly corner: "top left" | "top right" | "bottom right" | "bottom left";
  readonly box: Box;
}

// Where exploring got: every place, menu page and pop-up reached, each once; every tap made, reaching somewhere new or
// not; each Scene waited on until the World set something moving; every film made on the way, by its name; the picker;
// and each control dragged to the corners.
export interface Reaching {
  readonly reached: readonly Arrived[];
  readonly tapped: readonly Arrived[];
  readonly waited: readonly Arrived[];
  readonly films: ReadonlyMap<string, MotionReport>;
  readonly picker: Picker;
  readonly docked: readonly Docked[];
}
// A place reached, with all it shows.
export interface Arrived {
  readonly name: string;
  readonly scene: string;
  readonly taps: readonly number[];
  readonly film: string;
  readonly look: Look;
}
// What a page shows: as the pure piece says, the place kind, the sign-in's and the menu as open; and as drawn, the
// place's own look, whether the menu's button sits high, so the menu grows down, each pop-up open by its title, each
// control unfolded, what each text field holds, each control a finger can tap, by its place among those shown, and
// each run of words.
interface Look {
  readonly showing: NonNullable<ReturnType<TryPage["showing"]>>;
  readonly main: string;
  readonly menuHigh: boolean;
  readonly popUps: readonly string[];
  readonly unfolded: readonly string[];
  readonly fields: readonly string[];
  readonly controls: readonly { readonly at: number; readonly name: string; readonly reach: number }[];
  readonly words: Reached["words"];
}
// What tells one place, menu page or pop-up from another, all `look` shows but its controls, fields and words: a menu
// page by itself, as it covers the place; the menu's rows by the place, grown up or down.
const keyOf = ({ showing, main, menuHigh, popUps, unfolded }: Look) =>
  [
    ...(showing.menu === "closed" || showing.menu === "rows" ? [showing.place, main] : []),
    showing.signIn,
    showing.menu === "rows" && menuHigh ? "rows grown down" : showing.menu,
    popUps.join(" + "),
    unfolded.join(" + "),
  ].join(" | ");

// What a place reached shows of itself outside the Harness.
export const reachedShown = ({ look, ...reached }: Arrived): Reached => ({
  ...reached,
  place: look.showing.place,
  menu: look.showing.menu,
  popUps: look.popUps,
  fields: look.fields,
  controls: look.controls.map(({ name, reach }) => ({ name, reach })),
  words: look.words,
});

// Every Scene the try page offers but the longest-figures twins, and those `named` picks (each whole, or a start
// followed by "*"; all if none is named). Fails, listing the Scenes, if a name picks none.
export function scenesPicked(named: readonly string[]): { offered: string[]; drawn: string[] } {
  const offered = SCENES.map(({ name }) => name).filter((scene) => !scene.endsWith(FIGURES.longest.sceneEnding));
  const picks = (name: string, scene: string) =>
    name.endsWith("*") ? scene.startsWith(name.slice(0, -1)) : scene === name;
  const unknown = named.filter((name) => !offered.some((scene) => picks(name, scene)));
  if (unknown.length > 0) {
    throw new Error(`No Scene is named ${unknown.join(" or ")}; the Scenes are:\n${offered.join("\n")}`);
  }
  const drawn = offered.filter((scene) => named.length === 0 || named.some((name) => picks(name, scene)));
  scenesExplored(drawn, offered);
  return { offered, drawn };
}

// Opens each of `scenes`, then films a tap of every control shown, a level at a time, DEPTH taps deep, tapping on only
// from what is new; each is named by the first way to it, in Scene and control order.
export async function reachedFrom(scenes: readonly string[]): Promise<Reaching> {
  const films = new Map<string, MotionReport>();
  const tapped: Arrived[] = [];
  const waited: Arrived[] = [];
  const docked: Docked[] = [];
  const reachedTo = async (scene: string, taps: readonly number[]): Promise<Arrived> =>
    await onPage(FILMED, scene, async (page, gestures) => {
      const filming = { scene, gestures, films };
      const opened = async () => {
        await page.goto(tryPage(scene));
        return true;
      };
      await (taps.length === 0 ? filmed(page, filming, opened, null) : opened());
      await settled(page);
      for (const [made, at] of taps.entries()) {
        filmedFromNow(page, made === taps.length - 1 ? filming : null);
        await tappedOn(page, at, gestures);
      }
      return {
        name: taps.length === 0 ? scene : filmName(scene, gestures),
        scene,
        taps,
        film: filmName(scene, gestures),
        look: await looked(page),
      };
    });
  // A Scene's opening, opened afresh, as filming its opening moves its time on, waited on then dragged about.
  const waitedFrom = async (scene: string) =>
    await onPage(FILMED, scene, async (page) => {
      await page.goto(tryPage(scene));
      await settled(page);
      waited.push(...(await waitedOn(page, scene, films)));
      docked.push(...(await dockedIn(page, scene)));
    });
  const seen = new Set<string>();
  const reached: Arrived[] = [];
  const fresh = (all: readonly Arrived[]) => {
    tapped.push(...all);
    const unseen = all.filter((one) => !seen.has(keyOf(one.look)) && seen.add(keyOf(one.look)));
    reached.push(...unseen);
    return unseen;
  };
  let picker: Picker = { offered: [], picked: NO_SCENE, opened: null, shows: [] };
  const opened = await eachAtOnce(
    [
      ...scenes.map((scene) => ({ scene, job: "opening" })),
      { scene: NO_SCENE, job: "picker" },
      ...scenes.map((scene) => ({ scene, job: "waiting" })),
    ],
    async ({ scene, job }) => {
      if (job === "opening") {
        return await reachedTo(scene, []);
      }
      if (job === "picker") {
        picker = await pickerTried(scenes[0] ?? NO_SCENE);
      } else {
        await waitedFrom(scene);
      }
      return undefined;
    },
  );
  const openings = opened.filter((one) => one !== undefined);
  // Every Scene's opening is a place of its own, as each Scene shows its own figures.
  for (const one of openings) {
    seen.add(keyOf(one.look));
  }
  reached.push(...openings);
  let level: readonly Arrived[] = openings;
  for (let depth = 1; depth <= DEPTH; depth++) {
    const tapping = level.flatMap((from) => from.look.controls.map(({ at }) => ({ from, at })));
    level = fresh(await eachAtOnce(tapping, ({ from, at }) => reachedTo(from.scene, [...from.taps, at])));
  }
  await keptClosed();
  const byOrder = (one: { readonly scene: string }, other: { readonly scene: string }) =>
    scenes.indexOf(one.scene) - scenes.indexOf(other.scene);
  return {
    reached,
    tapped,
    waited: waited.sort(byOrder),
    films,
    picker,
    docked: docked.sort(byOrder),
  };
}

// Opens the try page on no Scene, as exploring holds the phone, and taps the Scene `picked` it offers, if it does.
async function pickerTried(picked: string): Promise<Picker> {
  return await onPage(FILMED, NO_SCENE, async (page, gestures) => {
    await page.goto(tryPage(NO_SCENE));
    await settled(page);
    const offered = await page.getByRole("button").allTextContents();
    const row = page.getByRole("button", { name: picked, exact: true }).first();
    if (offered.includes(picked)) {
      await row.scrollIntoViewIfNeeded();
      const box = await row.boundingBox();
      if (box === null) {
        throw new Error("A row scrolled into view is drawn");
      }
      gestures.push(`tap ${picked}`);
      await Promise.all([
        page.waitForURL(tryPage(picked)),
        finger.tap(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }),
      ]);
      await settled(page);
    }
    return {
      offered,
      picked,
      opened: new URL(page.url()).searchParams.get("scene"),
      shows: offered.includes(picked) ? (await looked(page)).controls.map(({ name }) => name) : [],
    };
  });
}

// Waits on `page`, a Scene's opening standing still, until the World sets something moving, then films it into
// `films` as the Scene's wait, what it reached waited; nothing if nothing moves within the longest wait.
async function waitedOn(page: Page, scene: string, films: Map<string, MotionReport>): Promise<Arrived[]> {
  const filming: Filming = { scene, gestures: ["waits"], films };
  await filmed(page, filming, () => steppedUntil(page, "moving", LONGEST_WAIT), null);
  const film = filmName(scene, filming.gestures);
  if (!films.has(film)) {
    return [];
  }
  await settled(page);
  return [{ name: film, scene, taps: [], film, look: await looked(page) }];
}

// Drags each control on `page`, a Scene's opening, that takes a drag itself to each corner of the screen in turn,
// standing still after each, and gives where it sits after each.
async function dockedIn(page: Page, scene: string): Promise<Docked[]> {
  const screen = page.viewportSize();
  if (screen === null) {
    throw new Error("Every phone has a screen size");
  }
  const corners = [
    { corner: "top left", x: 0, y: 0 },
    { corner: "top right", x: screen.width, y: 0 },
    { corner: "bottom right", x: screen.width, y: screen.height },
    { corner: "bottom left", x: 0, y: screen.height },
  ] as const;
  const docked: Docked[] = [];
  for (const control of await page.evaluate(() => (window as unknown as Tapping).dragged())) {
    for (const { corner, ...to } of corners) {
      const box = await page.evaluate((at) => (window as unknown as Tapping).boxOf(at), control.at);
      if (box === null) {
        break;
      }
      await finger.drag(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }, to);
      await settled(page);
      const now = await page.evaluate((at) => (window as unknown as Tapping).boxOf(at), control.at);
      if (now !== null) {
        docked.push({ scene, control: control.name, corner, box: now });
      }
    }
  }
  return docked;
}

// Taps the control in place `at` among those shown on `page`, once scrolled to, adding it to `gestures` unless the tap
// is filmed, which names it itself; then lets the page stand still.
export async function tappedOn(page: Page, at: number, gestures: string[]): Promise<void> {
  const point = await page.evaluate((at) => (window as unknown as Tapping).pointOn(at), at);
  if (point === null) {
    throw new Error(`control ${at} shown is tapped`);
  }
  if (!isFilmed(page)) {
    gestures.push(`tap ${point.name}`);
  }
  await finger.tap(page, { x: point.x, y: point.y });
  await settled(page);
}

// What `page` shows, as the pure piece says and as drawn.
async function looked(page: Page): Promise<Look> {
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
  // Scrolls the control in place `at` among those shown into view, and gives the point on it to tap, with what a
  // person would call what is drawn there; null if none is.
  pointOn(at: number): (Point & { readonly name: string }) | null;
  // Each control shown that takes a drag itself, so nothing scrolls, by its place among those shown and name.
  dragged(): { readonly at: number; readonly name: string }[];
  // The box of the control in place `at` among those shown; null if none is.
  boxOf(at: number): Box | null;
  // Each run of words shown, with the control a tap on its middle reaches, by name, if any.
  wordsShown(): Reached["words"];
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
      const point = control === undefined ? null : tappedAt(control);
      if (point === null) {
        return null;
      }
      const drawn = document.elementFromPoint(point.x, point.y);
      return { ...point, name: nameOf(drawn?.closest("button, a, input, [role]") ?? drawn) };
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
