// The rule that nothing is hidden, read in the page as it stands: no words and no control lie under another part of it but
// the menu's button, or where no scrolling brings them on screen.

import type { Covering } from "./phone";

// Run in the page: each run of words and control hidden however it is scrolled, by another part of the page or of the
// phone in `covering`, or off the screen; not what is inert, nor the page itself under the keyboard, which Safari scrolls.
export function hidden(covering: Covering): string[] {
  // A grid of points over each line of words or control, closer than the narrowest part that could hide one: guessed.
  const [ACROSS, DOWN] = [8, 4];
  // What hides a point until it is seen on the screen.
  const OFF_THE_SCREEN = "the edge of the screen";
  // How far in from its edges: a page scrolls, and is asked what is at a point, only to a whole pixel.
  const INSET = 2;
  // How far each step of a scroll moves, in CSS pixels: less than a control, so all that scrolls is seen in the least
  // room between two parts that stay; guessed.
  const STEP = 40;
  interface Subject {
    readonly name: string;
    readonly holder: Element;
    // The words, or null for a control.
    readonly text: Text | null;
    readonly kept: boolean;
    readonly points: number;
    // What hides each point not yet seen clear, by its line and place in it, or null where it was seen not to be drawn, as
    // at a rounded corner.
    readonly left: Map<string, string | null>;
  }
  const live = (element: Element) =>
    element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const isFixed = (element: Element | null): boolean =>
    element !== null && (getComputedStyle(element).position === "fixed" || isFixed(element.parentElement));
  const linesOf = (of: Element | Text) => {
    if (of instanceof Element) {
      return [of.getBoundingClientRect()];
    }
    const range = document.createRange();
    range.selectNodeContents(of);
    return [...range.getClientRects()];
  };
  const pointsOf = (of: Element | Text) =>
    linesOf(of).flatMap((line, at) => {
      const [columns, rows] = [Math.ceil(line.width / ACROSS), Math.ceil(line.height / DOWN)];
      return Array.from({ length: (columns + 1) * (rows + 1) }, (_, each) => {
        const [column, row] = [each % (columns + 1), Math.floor(each / (columns + 1))];
        return {
          key: `${at} ${column} ${row}`,
          x: line.left + INSET + ((line.width - 2 * INSET) * column) / Math.max(1, columns),
          y: line.top + INSET + ((line.height - 2 * INSET) * row) / Math.max(1, rows),
        };
      });
    });
  const nameOf = (element: Element) =>
    element.getAttribute("aria-label") ??
    (element.textContent?.trim().slice(0, 60) || element.getAttribute("class") || element.tagName.toLowerCase());

  // Whether `element` draws anything of its own at a point: a surface, a picture, or words there.
  const drawn = new Map<Element, boolean>();
  const drawsASurface = (element: Element) => {
    const known = drawn.get(element);
    if (known !== undefined) {
      return known;
    }
    const surfaced = [null, "::before", "::after"].some((part) => {
      const look = getComputedStyle(element, part);
      return (
        (part === null || look.content !== "none") &&
        (!/^(transparent|rgba\(.*, 0\))$/.test(look.backgroundColor) ||
          look.backgroundImage !== "none" ||
          !["none", "", undefined].includes(look.backdropFilter))
      );
    });
    const draws =
      element.checkVisibility({ opacityProperty: true }) &&
      (surfaced || element.matches("svg *, img, canvas, video, input"));
    drawn.set(element, draws);
    return draws;
  };
  const drawsAt = (element: Element, x: number, y: number) =>
    drawsASurface(element) ||
    (element.checkVisibility({ opacityProperty: true }) &&
      [...element.childNodes].some(
        (node) =>
          node instanceof Text &&
          node.data.trim() !== "" &&
          linesOf(node).some((line) => x > line.left && x < line.right && y > line.top && y < line.bottom),
      ));

  const subjects: Subject[] = [];
  const given = (name: string, holder: Element, text: Text | null) => {
    const left = new Map(pointsOf(text ?? holder).map(({ key }) => [key, OFF_THE_SCREEN]));
    subjects.push({ name, holder, text, kept: isFixed(holder), points: left.size, left });
  };
  for (const control of document.querySelectorAll("button, input, a[href], [role=button]")) {
    const { left, top, right, bottom } = control.getBoundingClientRect();
    // The frosted page around a pop-up, which closes it, lies under it by design.
    const around = left <= 0 && top <= 0 && right >= innerWidth && bottom >= innerHeight;
    if (live(control) && !around) {
      given(`"${nameOf(control)}", a control`, control, null);
    }
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let text = walker.nextNode() as Text | null; text !== null; text = walker.nextNode() as Text | null) {
    const holder = text.parentElement;
    if (text.data.trim() !== "" && holder !== null && live(holder)) {
      given(`"${text.data.trim().slice(0, 60)}", words`, holder, text);
    }
  }

  // What hides `subject` at a point: null for nothing, and undefined where it isn't drawn there.
  const hiddenBy = ({ holder, text, kept }: Subject, x: number, y: number): string | null | undefined => {
    const own = (element: Element) => element === holder || (text === null && holder.contains(element));
    const top = document.elementFromPoint(x, y);
    if (top === null) {
      return OFF_THE_SCREEN;
    }
    if (!own(top)) {
      const stack = document.elementsFromPoint(x, y);
      const at = stack.findIndex(own);
      if (at < 0) {
        return undefined;
      }
      // The menu's button, closed, may lie over anything, as whoever uses the page moves it where they like.
      const over = stack
        .slice(0, at)
        .find((element) => element.closest('.menu-button[aria-expanded="false"]') === null && drawsAt(element, x, y));
      if (over !== undefined) {
        const by = over.closest("button, a[href]") ?? over.closest("[class], [id]") ?? over;
        const label = by.getAttribute("aria-label");
        return label === null ? `.${by.getAttribute("class") || by.id || by.tagName.toLowerCase()}` : `"${label}"`;
      }
    }
    const on = (part: { x: number; y: number; width: number; height: number }) =>
      x >= part.x && x <= part.x + part.width && y >= part.y && y <= part.y + part.height;
    if (covering.hardware.some(on)) {
      return "the notch or the home bar";
    }
    return kept && covering.keyboard !== null && on(covering.keyboard) ? "the keyboard" : null;
  };
  // Looks at every point not yet seen clear, as the page is scrolled now.
  const look = () => {
    for (const subject of subjects) {
      if (subject.left.size === 0) {
        continue;
      }
      for (const { key, x, y } of pointsOf(subject.text ?? subject.holder)) {
        if (!subject.left.has(key)) {
          continue;
        }
        const by = hiddenBy(subject, x, y);
        if (by === null) {
          subject.left.delete(key);
        } else if (by !== OFF_THE_SCREEN && (by !== undefined || subject.left.get(key) === OFF_THE_SCREEN)) {
          subject.left.set(key, by ?? null);
        }
      }
    }
  };

  // A tap passes through some of what is drawn, which hides what is under it all the same.
  const found = new CSSStyleSheet();
  found.replaceSync("* { pointer-events: auto !important; }");
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, found];
  look();
  const page = document.documentElement;
  const scrolling = [page, ...document.querySelectorAll<HTMLElement>("body *")].filter((element) => {
    const { overflowY } = getComputedStyle(element);
    const scrolls = element === page ? overflowY !== "hidden" : overflowY === "auto" || overflowY === "scroll";
    return scrolls && element.scrollHeight > element.clientHeight + 1 && element.closest("[inert]") === null;
  });
  for (const element of scrolling) {
    const was = element.scrollTop;
    const room = element.scrollHeight - element.clientHeight;
    const steps = Math.ceil(room / STEP);
    for (let step = 0; step <= steps; step++) {
      element.scrollTop = (room * step) / steps;
      look();
    }
    element.scrollTop = was;
  }
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((sheet) => sheet !== found);
  return subjects.flatMap(({ name, points, left }) => {
    const by = [...new Set(left.values())].filter((each) => each !== null);
    if (by.length > 0) {
      return [`${name}, is hidden by ${by.join(" and ")}`];
    }
    return left.size === points ? [`${name}, is drawn nowhere it can be scrolled to`] : [];
  });
}
