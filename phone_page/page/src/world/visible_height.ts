// The one place the Phone page hears a size change: of Safari's controls, the keyboard, or what it shows. Style sheets
// place everything by --visible-height, set here. A Static check refuses another listener (phone_page_sizes.grit).
import { tokenNumber } from "../look/token_values";

// The tallest page that is drawn tighter, in CSS pixels with all of Safari's controls showing. Under about 692 the Menu
// can't hold every language at the roomier sizes.
const TIGHT_UP_TO = 690;

/**
 * Keeps --visible-height to what shows of the page between Safari's controls and above the keyboard, and marks a short
 * page `tight`. Zooming in changes neither. The function returned stops it.
 */
export function visibleHeightFollowed(): () => void {
  const viewport = window.visualViewport;
  if (viewport === null) {
    return () => undefined;
  }
  const page = document.documentElement;
  const followed = () => {
    page.style.setProperty("--visible-height", `${viewport.height * viewport.scale}px`);
    page.classList.toggle("tight", tokenNumber("--shortest-page") <= TIGHT_UP_TO);
  };
  followed();
  viewport.addEventListener("resize", followed);
  return () => viewport.removeEventListener("resize", followed);
}

/** Calls `then` each time one of `elements`, or the visible height, may have changed size. For following the newest words
 * only, never to place anything. The function returned stops it. */
export function whenItsEndMoves(elements: readonly HTMLElement[], then: () => void): () => void {
  const grew = new ResizeObserver(then);
  for (const element of elements) {
    grew.observe(element);
  }
  // Heard after the listener above, which was there first, so --visible-height is already new.
  window.visualViewport?.addEventListener("resize", then);
  return () => {
    grew.disconnect();
    window.visualViewport?.removeEventListener("resize", then);
  };
}
