// How a page is read: what shows on it, what can be tapped, what is open over it and what anything on it is called.
// Everything that looks at a page asks this, so all of it means the same by each.

/** Where something's four sides are, in CSS pixels. */
export interface Sides {
  readonly left: number;
  readonly right: number;
  readonly top: number;
  readonly bottom: number;
}

/** What every page is given on its window, to be read with. */
export interface Reading {
  /** Whether `element` shows and can be reached: not inert, as what lies behind something over the page is. */
  live(element: Element): boolean;
  /** Each control that is live. */
  controls(): Element[];
  /** What is open over the page, such as the Menu; null for nothing. */
  openOver(): Element | null;
  /** The colour `element` is filled with, or "an image", such as a gradient; null where what is behind shows through. */
  fillOf(element: Element): string | null;
  /** Whether `element`, or what its style puts before or after what it holds, shows a colour, picture or blur of its own. */
  filled(element: Element): boolean;
  /** How far the parts around `element` that are within `within` let it show: endlessly where none cuts it off. */
  cutTo(element: Element, within: Element): Sides;
  /** Each element a finger can scroll, the page itself last; none inert. */
  scrolling(): Element[];
  /** Whether `element`, or something around it, is pinned to the screen. */
  pinned(element: Element | null): boolean;
  /** Each run of words that shows, in the page's order, and the element holding it. */
  words(): { readonly text: Text; readonly holder: Element }[];
  /** The runs of words `element` holds itself, not in a part of it. */
  ownWords(element: Element): Text[];
  /** Where each line of `text` is. */
  linesOf(text: Text): DOMRect[];
  /** `words` on one line, cut to as many as name a thing. */
  brief(words: string): string;
  /** What a person would know `element` by: its label, or the words in it; empty where it has neither. */
  named(element: Element): string;
  /** What the page's code calls `element`. */
  classed(element: Element): string;
  /** The colour the page shows past its ends. */
  colourPastItsEnds(): string;
  /** Has every element found at a point it is drawn at while `look` looks, though a tap passes through some. */
  allFound<Gives>(look: () => Gives): Gives;
  /** The colours of a picture, a PNG in base 64. */
  coloursOf(png: string): Promise<ImageData>;
}
declare global {
  interface Window {
    readonly reading: Reading;
  }
}

// Run in the page before its own script.
export function readingGiven(): void {
  // The most letters of its words a thing is named by; guessed.
  const MOST_NAMED = 60;
  const says = (text: Text) => text.data.trim() !== "";
  // The fill of `element`, or of what its style puts at `part` of it.
  const fillAt = (element: Element, part: "::before" | "::after" | null) => {
    const { backgroundColor, backgroundImage } = getComputedStyle(element, part);
    if (backgroundImage !== "none") {
      return "an image";
    }
    return /^(transparent|rgba\(.*, 0\)|color\(.* \/ 0\))$/.test(backgroundColor) ? null : backgroundColor;
  };
  const reading: Reading = {
    live: (element) =>
      element.closest("[inert]") === null &&
      element.checkVisibility({ opacityProperty: true, visibilityProperty: true }),
    controls: () =>
      [...document.querySelectorAll("button, input, a[href], [role=button]")].filter((each) => reading.live(each)),
    openOver: () => document.querySelector('[aria-modal="true"]'),
    fillOf: (element) => fillAt(element, null),
    filled: (element) =>
      element.checkVisibility({ opacityProperty: true }) &&
      (element.matches("svg *, img, canvas, input") ||
        ([null, "::before", "::after"] as const).some((part) => {
          const { content, backdropFilter } = getComputedStyle(element, part);
          return (
            (part === null || !/^(none|normal)$/.test(content)) &&
            (fillAt(element, part) !== null || !["none", "", undefined].includes(backdropFilter))
          );
        })),
    cutTo: (element, within) => {
      let [left, top, right, bottom] = [-Infinity, -Infinity, Infinity, Infinity];
      for (let around = element.parentElement; around !== null; around = around.parentElement) {
        if (around === within || !within.contains(around)) {
          break;
        }
        const { overflowX, overflowY } = getComputedStyle(around);
        const box = around.getBoundingClientRect();
        if (overflowX !== "visible") {
          [left, right] = [Math.max(left, box.left), Math.min(right, box.right)];
        }
        if (overflowY !== "visible") {
          [top, bottom] = [Math.max(top, box.top), Math.min(bottom, box.bottom)];
        }
      }
      return { left, top, right, bottom };
    },
    scrolling: () =>
      [...document.querySelectorAll("body *"), document.documentElement].filter(
        (element) =>
          element.scrollHeight > element.clientHeight + 1 &&
          (element === document.documentElement || /auto|scroll/.test(getComputedStyle(element).overflowY)) &&
          reading.live(element),
      ),
    pinned: (element) =>
      element !== null &&
      (/fixed|sticky/.test(getComputedStyle(element).position) || reading.pinned(element.parentElement)),
    words: () => {
      const found = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let text = walker.nextNode() as Text | null; text !== null; text = walker.nextNode() as Text | null) {
        const holder = text.parentElement;
        if (says(text) && holder !== null && reading.live(holder)) {
          found.push({ text, holder });
        }
      }
      return found;
    },
    ownWords: (element) => [...element.childNodes].filter((node) => node instanceof Text).filter(says),
    linesOf: (text) => {
      const range = document.createRange();
      range.selectNodeContents(text);
      return [...range.getClientRects()];
    },
    brief: (words) => words.replace(/\s+/g, " ").trim().slice(0, MOST_NAMED),
    named: (element) =>
      element.getAttribute("aria-label") ?? reading.brief(element instanceof HTMLElement ? element.innerText : ""),
    classed: (element) => {
      const its = element.closest("[class], [id]") ?? element;
      return its.getAttribute("class") || its.id || its.tagName.toLowerCase();
    },
    colourPastItsEnds: () => getComputedStyle(document.documentElement).backgroundColor,
    allFound: (look) => {
      const found = new CSSStyleSheet();
      found.replaceSync("*, ::before, ::after { pointer-events: auto !important; }");
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, found];
      const given = look();
      document.adoptedStyleSheets = document.adoptedStyleSheets.filter((sheet) => sheet !== found);
      return given;
    },
    coloursOf: async (png) => {
      const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
      const look = new OffscreenCanvas(drawn.width, drawn.height).getContext("2d") as OffscreenCanvasRenderingContext2D;
      look.drawImage(drawn, 0, 0);
      return look.getImageData(0, 0, drawn.width, drawn.height);
    },
  };
  Object.assign(window, { reading });
}
