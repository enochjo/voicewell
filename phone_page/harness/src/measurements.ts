// What a Screen shows, measured: the words, icons, controls and surfaces in view, each by an id and where it is on the
// whole phone.

import type { Page } from "playwright";
import type { Sides } from "./reading";
import type { Handset } from "./stress_states";

// One thing a Screen shows: a name a person would know it by, and where it is from the phone's top left.
export interface Thing extends Sides {
  readonly named: string;
  // Of words and icons: the colour they are drawn in, such as "#111111".
  readonly colour?: string;
  // Of controls and surfaces with a colour of their own: that colour, or "an image", such as a gradient.
  readonly fill?: string;
  // With a fill, how round its corners are, in CSS pixels: one number, or four, clockwise from the top left.
  readonly corners?: number | readonly number[];
  // Of a control that can't be tapped now: false.
  readonly tappable?: false;
}
type Kind = "words" | "icon" | "control" | "surface";

// Each thing by its id: its kind and which of that kind it is, from the top down, such as "words-3". The page's own is
// "page".
export type Measured = Readonly<Record<string, Thing>>;

// Everything in view on `page`, open on `phone`, to a tenth of a pixel.
export async function measuredOn(page: Page, phone: Handset): Promise<Measured> {
  const { width: right, pageTop: top, pageBottom: bottom } = phone;
  const measured: Record<string, Thing> = { page: { named: "the page", left: 0, right, top, bottom } };
  const counted = { words: 0, icon: 0, control: 0, surface: 0 } satisfies Record<Kind, number>;
  for (const { kind, ...thing } of await page.evaluate(thingsShown)) {
    counted[kind]++;
    measured[`${kind}-${counted[kind]}`] = { ...thing, top: thing.top + top, bottom: thing.bottom + top };
  }
  const rounded = JSON.stringify(measured, (_, value) =>
    typeof value === "number" ? Math.round(value * 10) / 10 : value,
  );
  return JSON.parse(rounded) as Measured;
}

// Whether the thing `id` is a control that shows only by what is on it, so nobody sees its edges.
export const showsNoShape = (id: string, thing: Thing) => id.startsWith("control-") && thing.fill === undefined;

// Run in the page: every thing in view, from the top down, each cut to what of it shows; not what is inert behind
// something over the page, nor a surface nobody can tell from the one it lies on.
function thingsShown() {
  type Shown = Thing & { readonly kind: Kind };
  // The least of a thing, in CSS pixels, that counts as showing, and the most two on the same place may differ; guessed.
  const LEAST = 1;
  type Look = Pick<Thing, "colour" | "fill" | "corners" | "tappable">;
  const things: Shown[] = [];

  const { live, linesOf, named, brief, fillOf, ...reading } = window.reading;
  // What of `box`, on `element`, is in view: inside the screen and every part around it that cuts off what overflows.
  const inView = (box: Sides, element: Element): Sides | null => {
    const cut = reading.cutTo(element, document.body);
    const [left, right] = [Math.max(box.left, cut.left, 0), Math.min(box.right, cut.right, innerWidth)];
    const [top, bottom] = [Math.max(box.top, cut.top, 0), Math.min(box.bottom, cut.bottom, innerHeight)];
    return right - left > LEAST && bottom - top > LEAST ? { left, right, top, bottom } : null;
  };
  const add = (kind: Kind, called: string, box: Sides, element: Element, look: Look) => {
    const shown = inView(box, element);
    const thing = shown && { kind, named: called, ...shown, ...look };
    if (thing !== null) {
      things.push(thing);
    }
    return thing;
  };
  // `colour` as red, green and blue, two letters each, with how much of it there is when what is behind shows through.
  const inHex = (colour: string) => {
    const [red, green, blue, solid = 1] = (/^rgba?\((.*)\)$/.exec(colour)?.[1] ?? "").split(",").map(Number);
    if (red === undefined || green === undefined || blue === undefined) {
      return colour;
    }
    const hex = `#${[red, green, blue].map((part) => part.toString(16).padStart(2, "0")).join("")}`;
    return solid === 1 ? hex : `${hex} at ${Math.round(solid * 100)}%`;
  };
  // `fill`, that of `element`, whose box is `box`, and its corners; nothing where it has no fill.
  const filledWith = (fill: string | null, element: Element, box: DOMRect): Look => {
    if (fill === null) {
      return {};
    }
    const look = getComputedStyle(element);
    const { width, height } = box;
    const [one, two, three, four] = [
      look.borderTopLeftRadius,
      look.borderTopRightRadius,
      look.borderBottomRightRadius,
      look.borderBottomLeftRadius,
    ].map((corner) =>
      corner.includes("%") ? (Number.parseFloat(corner) / 100) * width : Number.parseFloat(corner),
    ) as [number, number, number, number];
    // Corners that don't fit their box are all drawn smaller by the same share, as CSS asks.
    const share = Math.min(
      1,
      width / (one + two),
      width / (four + three),
      height / (one + four),
      height / (two + three),
    );
    const corners = [one, two, three, four].map((corner) => corner * share);
    const [first = 0] = corners;
    return {
      fill: inHex(fill),
      corners: corners.every((corner) => corner === first) ? first : corners,
    };
  };

  // A run of words is all a block holds, over however many lines and pieces, so no piece mid-line counts as an edge.
  const runs = new Map<Element, { words: string; boxes: DOMRect[]; part: Element; most: number }>();
  for (const { text, holder: part } of reading.words()) {
    let block = part;
    while (block.parentElement !== null && getComputedStyle(block).display === "inline") {
      block = block.parentElement;
    }
    const run = runs.get(block) ?? { words: "", boxes: [], part, most: 0 };
    runs.set(block, {
      words: run.words + text.data,
      boxes: [...run.boxes, ...linesOf(text)],
      ...(text.data.length > run.most ? { part, most: text.data.length } : { part: run.part, most: run.most }),
    });
  }
  for (const [block, { words, boxes, part }] of runs) {
    const box = {
      left: Math.min(...boxes.map(({ left }) => left)),
      right: Math.max(...boxes.map(({ right }) => right)),
      top: Math.min(...boxes.map(({ top }) => top)),
      bottom: Math.max(...boxes.map(({ bottom }) => bottom)),
    };
    // Words in several colours are said to have the colour of the part that says the most.
    const colour = inHex(getComputedStyle(part).color);
    add("words", brief(words), box, block, { colour });
  }

  for (const icon of document.querySelectorAll("svg")) {
    if (live(icon)) {
      // An icon says nothing itself, so it is named for the nearest part around it that does.
      let around: Element | null = icon;
      while (around !== null && named(around) === "") {
        around = around.parentElement;
      }
      const beside = around === null ? "" : named(around);
      const { fill, stroke } = getComputedStyle(icon.querySelector("path") ?? icon);
      const colour = inHex(fill === "none" ? stroke : fill);
      add("icon", `the icon in "${beside}"`, icon.getBoundingClientRect(), icon, { colour });
    }
  }
  const boxesTaken: { readonly box: DOMRect; readonly fill: string | null; readonly thing: Shown | null }[] = [];
  const same = (one: DOMRect, other: DOMRect) =>
    (["left", "right", "top", "bottom"] as const).every((edge) => Math.abs(one[edge] - other[edge]) < LEAST);
  const within = (one: DOMRect, other: DOMRect) =>
    one.left >= other.left && one.right <= other.right && one.top >= other.top && one.bottom <= other.bottom;
  const controls = new Set(reading.controls());
  for (const element of document.querySelectorAll("body *:not(svg, svg *)")) {
    const box = element.getBoundingClientRect();
    // What dims the page, and a place's own background, are the whole screen, not things on it.
    if (!live(element) || (box.width >= innerWidth && box.height >= innerHeight)) {
      continue;
    }
    const { boxShadow, borderLeftWidth } = getComputedStyle(element);
    const fill = fillOf(element);
    const edged = boxShadow !== "none" || Number.parseFloat(borderLeftWidth) > 0;
    const look = filledWith(fill, element, box);
    let thing: Shown | null;
    if (controls.has(element)) {
      const tapped: Look = element.matches(":disabled") ? { ...look, tappable: false } : look;
      thing = add("control", named(element), box, element, tapped);
    } else if (fill === null && !edged) {
      continue;
    } else {
      // What is drawn just where another thing is, such as the shape inside a control, is that thing's look.
      const drawnOn = boxesTaken.find((taken) => same(box, taken.box));
      if (drawnOn !== undefined) {
        if (drawnOn.thing !== null && drawnOn.thing.fill === undefined) {
          Object.assign(drawnOn.thing, look);
        }
        continue;
      }
      if (!edged && boxesTaken.some((taken) => taken.fill === fill && within(box, taken.box))) {
        continue;
      }
      thing = add("surface", `the surface holding "${named(element)}"`, box, element, look);
    }
    boxesTaken.push({ box, fill, thing });
  }
  return things.sort((one, other) => one.top - other.top || one.left - other.left);
}
