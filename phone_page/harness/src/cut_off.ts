// What Safari could end in a visible cut, read in the page as it stands: each thing pinned to the screen, with how far
// it and its shadow show, each box a place scrolls inside rather than with the page, and how far short of the page's
// top and bottom a place stops.

/** @public Where something starts and ends down the phone's screen, in CSS pixels from its top. */
export interface UpAndDown {
  readonly top: number;
  readonly bottom: number;
}
/** @public Something `what` names by its class and words, and where it shows. */
export interface Named extends UpAndDown {
  readonly what: string;
}
/** @public Something pinned to the screen, with all it holds, and where the shadows it casts show, null with none. */
export interface Pinned extends Named {
  readonly shadow: UpAndDown | null;
}

// How far past its edge a shadow shows, in blurs. A blur is two deviations of the bell curve it fades along (ADR 0190),
// which leaves a faint step; at two and a half, 0.6% is left, a quarter of a step of a screen's 255 for the page's shadow.
export const BLURS_SEEN = 1.25;

// Run in the page: what is pinned to the screen, and the boxes the place scrolls inside, in CSS pixels from the page's
// top. What a box around it cuts off isn't counted, nor what a pop-up scrolls, which is its own.
export function cutOff(blursSeen: number): { readonly pinned: Pinned[]; readonly boxes: Named[] } {
  const live = (element: Element) => element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const isPinned = (element: Element) => /fixed|sticky/.test(getComputedStyle(element).position);
  const whatIs = (element: Element) => {
    const titled = document.getElementById(element.getAttribute("aria-labelledby") ?? "");
    const words = element.getAttribute("aria-label") ?? (titled ?? element).textContent?.trim().slice(0, 40);
    return `${element.getAttribute("class") || element.tagName.toLowerCase()}${words ? ` "${words}"` : ""}`;
  };
  // `from` as far as the boxes around `element`, up to `root`, let it show; null where they hide it all.
  const shownOf = ({ top, bottom }: UpAndDown, element: Element, root: Element): UpAndDown | null => {
    let shown = { top, bottom };
    for (let at = element; at !== root && at.parentElement !== null; ) {
      at = at.parentElement;
      if (getComputedStyle(at).overflowY !== "visible") {
        const box = at.getBoundingClientRect();
        shown = { top: Math.max(shown.top, box.top), bottom: Math.min(shown.bottom, box.bottom) };
      }
    }
    return shown.top < shown.bottom ? shown : null;
  };
  // How far down each shadow `element` casts is moved, and how far past its edges it then shows. A box-shadow gives its
  // blur, then its spread; a drop-shadow, half its blur.
  const shadowsOf = (element: Element) => {
    const { boxShadow, filter } = getComputedStyle(element);
    const lengths = (shadow: string) => [...shadow.matchAll(/(-?[\d.]+)px/g)].map(([, length]) => Number(length));
    return [
      ...boxShadow
        .split(/,(?![^(]*\))/)
        .filter((shadow) => shadow !== "none" && !shadow.includes("inset"))
        .map(lengths)
        .map(([, down = 0, blur = 0, spread = 0]) => ({ down, past: spread + blursSeen * blur })),
      ...[...filter.matchAll(/drop-shadow\((?:[^()]|\([^()]*\))*\)/g)]
        .map(([shadow]) => lengths(shadow))
        .map(([, down = 0, halfBlur = 0]) => ({ down, past: blursSeen * 2 * halfBlur })),
    ];
  };
  const around = (all: readonly (UpAndDown | null)[]): UpAndDown | null => {
    const shown = all.filter((each) => each !== null);
    return shown.length === 0
      ? null
      : { top: Math.min(...shown.map(({ top }) => top)), bottom: Math.max(...shown.map(({ bottom }) => bottom)) };
  };
  const pinned = [...document.querySelectorAll("body *")]
    .filter((element) => isPinned(element) && live(element))
    .filter((element, _, all) => !all.some((other) => other !== element && other.contains(element)))
    .flatMap((root) => {
      const parts = [root, ...root.querySelectorAll("*")].filter(live);
      const itself = around(parts.map((part) => shownOf(part.getBoundingClientRect(), part, root)));
      const shadow = around(
        parts.flatMap((part) => {
          const { top, bottom } = part.getBoundingClientRect();
          return shadowsOf(part).map(({ down, past }) =>
            shownOf({ top: top + down - past, bottom: bottom + down + past }, part, root),
          );
        }),
      );
      return itself === null ? [] : [{ what: whatIs(root), ...itself, shadow }];
    });
  const boxes = [...document.querySelectorAll("body, #page, #page *")]
    .filter((element) => /auto|scroll/.test(getComputedStyle(element).overflowY))
    .filter((element) => element.scrollHeight > element.clientHeight + 1 && live(element))
    .map((element) => {
      const { top, bottom } = element.getBoundingClientRect();
      return { what: whatIs(element), top, bottom };
    });
  return { pinned, boxes };
}

// Run in the page: how far short of each end of the page, in CSS pixels, the place's words stop showing, scrolled partway so
// that a line of them crosses it, whatever covers them there but the menu's button; null where none can, or with a pop-up open.
export function stopsShort(): { readonly top: number | null; readonly bottom: number | null } {
  const page = document.documentElement;
  const room = page.scrollHeight - innerHeight;
  const place = document.querySelector("#page > main");
  if (place === null || document.querySelector('[aria-modal="true"]') !== null) {
    return { top: null, bottom: null };
  }
  const isInPinned = (element: Element | null): boolean =>
    element !== null && (/fixed|sticky/.test(getComputedStyle(element).position) || isInPinned(element.parentElement));
  const was = scrollY;
  // The middle of each line of words, as far down as it would be with the page scrolled to its start.
  const lines: { readonly holder: Element; readonly x: number; readonly y: number }[] = [];
  const walker = document.createTreeWalker(place, NodeFilter.SHOW_TEXT);
  for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) {
    const holder = text.parentElement;
    if (text.textContent?.trim() === "" || holder === null || isInPinned(holder)) {
      continue;
    }
    const range = document.createRange();
    range.selectNodeContents(text);
    for (const { left, top, width, height } of range.getClientRects()) {
      lines.push({ holder, x: left + width / 2, y: Math.round(was + top + height / 2) });
    }
  }
  // A tap passes through some of what is drawn, which covers what is under it all the same.
  const found = new CSSStyleSheet();
  found.replaceSync("*, ::before, ::after { pointer-events: auto !important; }");
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, found];
  // How far short of the row `end` of the page its words stop, looked for `inwards` from there, 1 down or -1 up.
  const shortOf = (end: number, inwards: 1 | -1) => {
    const [line] = lines
      .filter(({ y }) => y - end > 0 && y - end < room)
      .sort((one, other) => Math.abs(one.y - end - room / 2) - Math.abs(other.y - end - room / 2));
    if (line === undefined) {
      return null;
    }
    const shows = (short: number) => {
      page.scrollTop = line.y - end - inwards * short;
      const over = document
        .elementsFromPoint(line.x, line.y - page.scrollTop)
        .find((element) => element.closest(".menu-button") === null);
      return over !== undefined && line.holder.contains(over);
    };
    let short = 0;
    while (short < innerHeight && !shows(short)) {
      short += 1;
    }
    return short;
  };
  const short = { top: shortOf(0, 1), bottom: shortOf(innerHeight - 1, -1) };
  page.scrollTop = was;
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((sheet) => sheet !== found);
  return short;
}
