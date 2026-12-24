// The one place the Phone page hears a size change: of Safari's controls, the keyboard, or what it shows. Style sheets
// place everything by --visible-height, set here. A Static check refuses another listener (phone_page_sizes.grit).
import { tokenNumber } from "../look/token_values";

// The tallest page, in CSS pixels with all of Safari's controls showing, that is drawn tighter to let the Menu hold every
// language.
const TIGHT_UP_TO = 692;

// Whatever follows the newest words, each told once --visible-height holds the new height.
const followers = new Set<() => void>();

/**
 * Keeps --visible-height to what shows of the page between Safari's controls and above the keyboard, and marks a short
 * page `tight`, for as long as the page is open. Zooming in changes neither.
 */
export function followVisibleHeight(): void {
  const viewport = window.visualViewport;
  if (viewport === null) {
    return;
  }
  const page = document.documentElement;
  const followed = () => {
    page.style.setProperty("--visible-height", `${viewport.height * viewport.scale}px`);
    page.classList.toggle("tight", tokenNumber("--shortest-page") <= TIGHT_UP_TO);
    for (const endMoved of followers) {
      endMoved();
    }
  };
  followed();
  viewport.addEventListener("resize", followed);
}

/** Calls `then` each time one of `elements`, or the visible height, may have changed size, until the function returned is
 * called. */
export function whenItsEndMoves(elements: readonly HTMLElement[], then: () => void): () => void {
  const grew = new ResizeObserver(then);
  for (const element of elements) {
    grew.observe(element);
  }
  followers.add(then);
  return () => {
    grew.disconnect();
    followers.delete(then);
  };
}
