// Opening a Screen directly, on a page that loads once, and the list of Screens, as each stands once opened.

import type { Page } from "playwright";
import { SCENES } from "../../scripted/src/scenes";
import type { TryPage } from "../../scripted/src/try";
import { type Look, looked } from "./looking";
import { eachAtOnce, FIGURES, FILMED, keyboardLowered, NO_SCENE, onPage, settled, tryPage } from "./phone";

/** @public Every Screen on the list, by name, in the order the try page offers them. */
export const SCREENS: readonly string[] = SCENES.map(({ name }) => name).filter(
  (name) => !name.endsWith(FIGURES.longest.sceneEnding),
);

/** @public Each Screen `named` picks, whole or by a start followed by "*"; every Screen if none is named. Fails,
 * listing the Screens, if a name picks none. */
export function screensNamed(named: readonly string[]): readonly string[] {
  const picks = (name: string, screen: string) =>
    name.endsWith("*") ? screen.startsWith(name.slice(0, -1)) : screen === name;
  const unknown = named.filter((name) => !SCREENS.some((screen) => picks(name, screen)));
  if (unknown.length > 0) {
    throw new Error(`No Screen is named ${unknown.join(" or ")}; the Screens are:\n${SCREENS.join("\n")}`);
  }
  return SCREENS.filter((screen) => named.length === 0 || named.some((name) => picks(name, screen)));
}

// How a Screen is opened on a page, in place of whatever was open: directly, on a page loaded once, whatever it showed
// before; or on a page loaded for it.
export type Opens = (page: Page, screen: string) => Promise<void>;
export const directly: Opens = async (page, screen) => {
  if (!page.url().startsWith("https:")) {
    await pageLoaded(page);
  }
  await keyboardLowered(page);
  await page.evaluate(stylesReloaded);
  await page.evaluate((name) => (window as unknown as TryPage).sceneOpened(name), screen);
};
export const afresh: Opens = async (page, screen) => {
  await pageLoaded(page);
  await directly(page, screen);
};
// Loads the try page on its picker, then gives something the focus by a tap: until one has, WebKit rings what the page
// itself focuses, as it does a pop-up opened directly, which a person opens by tapping.
async function pageLoaded(page: Page): Promise<void> {
  await page.goto(tryPage(NO_SCENE));
  await page.evaluate(() => {
    const tapped = document.createElement("div");
    tapped.tabIndex = -1;
    tapped.style.cssText = "position: fixed; inset: 0;";
    tapped.addEventListener("click", () => tapped.remove());
    document.body.append(tapped);
  });
  await page.touchscreen.tap(1, 1);
}

// Every Screen on the list, by name, as it stands once opened directly.
export async function screensListed(): Promise<ReadonlyMap<string, Look>> {
  const looks = await eachAtOnce(SCREENS, (name) =>
    onPage(FILMED, name, async (page) => {
      await directly(page, name);
      await settled(page);
      return await looked(page);
    }),
  );
  return new Map(SCREENS.map((name, at) => [name, looks[at] as Look]));
}

// Loads the page's styles again. WebKit keeps a gradient as it was first drawn, a few seconds long; drawn first by a
// screenshot, it is undithered, so the waiting card's stripes would differ with the Screen photographed before.
async function stylesReloaded(): Promise<void> {
  for (const link of document.querySelectorAll("link[rel=stylesheet]")) {
    const again = link.cloneNode() as HTMLLinkElement;
    await new Promise((done) => {
      again.onload = done;
      link.after(again);
    });
    link.remove();
  }
}
