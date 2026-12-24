// The iPhone's keyboard, stood in for, as headless WebKit has none: a page hears it come up as Safari would tell it.

import type { BrowserContext, Page } from "playwright";

// Gives every page of `context` a keyboard, down until raised.
export const keyboardGiven = (context: BrowserContext): Promise<unknown> => context.addInitScript(keyboardFaked);

// Raises the keyboard `height` CSS pixels over the bottom of `page`; 0 puts it away.
export const keyboardRaised = (page: Page, height: number): Promise<void> =>
  page.evaluate((to) => window.keyboardRaised(to), height);

// Run in the page before its own script: Safari's visual viewport, which the keyboard shrinks, telling the page, while
// the layout viewport stays whole, as on an iPhone; headless WebKit's never shrinks.
function keyboardFaked(): void {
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
  const faked: KeyboardFaked = {
    keyboardRaised: (height) => {
      covered = height;
      shown.dispatchEvent(new Event("resize"));
    },
  };
  Object.assign(window, faked);
}
// What a page is given on its window to raise the keyboard `height` CSS pixels over its bottom.
interface KeyboardFaked {
  keyboardRaised(height: number): void;
}
declare global {
  interface Window extends KeyboardFaked {}
}
