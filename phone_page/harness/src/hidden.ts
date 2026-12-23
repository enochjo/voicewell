// The rule that everything a Screen shows can be seen and reached.

import type { Rule } from "./rule";
import { type Surroundings, surroundingsIn } from "./stress_states";

// No words or control are hidden however the page is scrolled: by another part of the page or of the phone, cut off, or
// off the screen. With something open over the page, no control behind it can be reached.
export const nothingIsHidden: Rule = (page, state) => page.evaluate(hiddenOn, surroundingsIn(state));

// Run in the page: each run of words and control hidden, and what by. What is inert isn't counted, nor what scrolls
// with the page under the keyboard, as Safari scrolls it clear.
function hiddenOn({ hardware, keyboard }: Surroundings): string[] {
  // A grid of points over each line of words or control, closer than the narrowest part that could hide one: guessed.
  const [ACROSS, DOWN] = [8, 4];
  // What hides a point until it is seen on the screen.
  const OFF_THE_SCREEN = "the edge of the screen";
  const CUT_OFF = "what cuts it off";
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
  const { linesOf: allLinesOf, ...reading } = window.reading;
  const { filled, pinned, named, brief } = reading;
  const linesOf = (of: Element | Text) => {
    if (of instanceof Element) {
      return [of.getBoundingClientRect()];
    }
    // A name people made, and what a Voice being named said, may end short, in an ellipsis: only as much of it as has room
    // is meant to show.
    const short = of.parentElement?.closest(".made-name, .naming-said");
    if (!short) {
      return allLinesOf(of);
    }
    const { right, bottom } = short.getBoundingClientRect();
    const room = right - Number.parseFloat(getComputedStyle(short).paddingRight);
    return allLinesOf(of)
      .filter(({ top }) => top < bottom - 1)
      .map(({ x, y, right: ends, height }) => new DOMRect(x, y, Math.min(ends, room) - x, height));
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

  // Whether `element` draws anything of its own at a point: a surface, a picture, or words there.
  const drawn = new Map<Element, boolean>();
  const drawsASurface = (element: Element) => {
    const draws = drawn.get(element) ?? filled(element);
    drawn.set(element, draws);
    return draws;
  };
  const drawsAt = (element: Element, x: number, y: number) =>
    drawsASurface(element) ||
    (element.checkVisibility({ opacityProperty: true }) &&
      reading
        .ownWords(element)
        .flatMap(linesOf)
        .some((line) => x > line.left && x < line.right && y > line.top && y < line.bottom));

  const subjects: Subject[] = [];
  const given = (name: string, holder: Element, text: Text | null) => {
    const left = new Map(pointsOf(text ?? holder).map(({ key }) => [key, OFF_THE_SCREEN]));
    subjects.push({ name, holder, text, kept: pinned(holder), points: left.size, left });
  };
  const controls = reading.controls();
  for (const control of controls) {
    const { left, top, right, bottom } = control.getBoundingClientRect();
    // What closes something over the page, all around it, lies under it by design; it ends with the page, which may be a
    // part of a pixel off the screen's end.
    const around = left <= 0 && top < 1 && right >= innerWidth && bottom > innerHeight - 1;
    if (!around) {
      given(`"${named(control) || reading.classed(control)}", a control`, control, null);
    }
  }
  // Behind something open over the page nothing may be reached, so there is no more to look for if any is.
  const over = reading.openOver();
  const reached = subjects.filter(({ holder }) => over !== null && !over.contains(holder));
  if (reached.length > 0) {
    return reached.map(({ name }) => `${name}, can be reached behind what lies over the page`);
  }
  for (const { text, holder } of reading.words()) {
    given(`"${brief(text.data)}", words`, holder, text);
  }

  // What hides `subject` at a point: null for nothing, and undefined where it isn't drawn there.
  const hiddenBy = ({ holder, text, kept }: Subject, x: number, y: number): string | null | undefined => {
    const own = (element: Element) => element === holder || (text === null && holder.contains(element));
    const top = document.elementFromPoint(x, y);
    if (top !== null && !own(top)) {
      const stack = document.elementsFromPoint(x, y);
      const at = stack.findIndex(own);
      // At a rounded corner a control isn't drawn; words always are, unless cut off.
      if (at < 0) {
        return text === null ? undefined : CUT_OFF;
      }
      const over = stack.slice(0, at).find((element) => drawsAt(element, x, y));
      if (over !== undefined) {
        const by = controls.find((control) => control.contains(over)) ?? over;
        return by.getAttribute("aria-label") ?? reading.classed(by);
      }
    }
    const on = (part: { x: number; y: number; width: number; height: number }) =>
      x >= part.x && x <= part.x + part.width && y >= part.y && y <= part.y + part.height;
    if (hardware.some(on)) {
      return "the notch or the home bar";
    }
    return kept && keyboard !== null && on(keyboard) ? "the keyboard" : null;
  };
  // Looks at every point not yet seen clear, as the page is scrolled now.
  const look = () => {
    for (const subject of subjects) {
      if (subject.left.size === 0) {
        continue;
      }
      for (const { key, x, y } of pointsOf(subject.text ?? subject.holder)) {
        const onScreen = x >= 0 && y >= 0 && x < innerWidth && y < innerHeight;
        if (!onScreen || !subject.left.has(key)) {
          continue;
        }
        const by = hiddenBy(subject, x, y);
        if (by === null) {
          subject.left.delete(key);
        } else if (by !== undefined || subject.left.get(key) === OFF_THE_SCREEN) {
          subject.left.set(key, by ?? null);
        }
      }
    }
  };

  reading.allFound(() => {
    look();
    for (const element of reading.scrolling()) {
      const was = element.scrollTop;
      const room = element.scrollHeight - element.clientHeight;
      const steps = Math.ceil(room / STEP);
      for (let step = 0; step <= steps; step++) {
        element.scrollTop = (room * step) / steps;
        look();
      }
      element.scrollTop = was;
    }
  });
  return subjects.flatMap(({ name, points, left }) => {
    const by = [...new Set(left.values())].filter((each) => each !== null);
    if (by.length > 0) {
      return [`${name}, is hidden by ${by.join(" and ")}`];
    }
    return left.size === points ? [`${name}, is drawn nowhere it can be scrolled to`] : [];
  });
}
