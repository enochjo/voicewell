// What a Screen shows, read in the page as it stands: where each run of words, icon, control and surface sits, and its
// colour and corners. It gives facts only; which of them break a rule is the design reviewer's to say.

// Where something's four sides are, in CSS pixels from the page's top left, or from the phone's where it is given with a
// picture of the whole phone.
export interface Sides {
  readonly left: number;
  readonly right: number;
  readonly top: number;
  readonly bottom: number;
}

/** @public One thing a Screen shows: what it is, a name a person would know it by, and where it is. */
export interface Thing extends Sides {
  readonly kind: "words" | "icon" | "control" | "surface";
  readonly named: string;
  /** Of words and icons: the colour they are drawn in, such as "#111111". */
  readonly colour?: string;
  /** Of controls and surfaces with a colour of their own: that colour, or "an image", such as a gradient. */
  readonly fill?: string;
  /** With a fill, how round its corners are, in CSS pixels: one number, or four, clockwise from the top left. */
  readonly corners?: number | readonly number[];
  /** Of a control that can't be tapped now: false. */
  readonly tappable?: false;
}

// Run in the page: every thing in view, from the top down, each cut to what of it shows; not what a pop-up covers and
// makes inert, nor a surface nobody can tell from the one it lies on.
export function thingsShown(): Thing[] {
  // The most letters of its words a thing is named by; guessed.
  const MOST_NAMED = 60;
  // The least of a thing, in CSS pixels, that counts as showing, and the most two on the same place may differ; guessed.
  const LEAST = 1;
  type Look = Pick<Thing, "colour" | "fill" | "corners" | "tappable">;
  const things: Thing[] = [];

  const live = (element: Element) =>
    element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  // What of `box`, on `element`, is in view: inside the screen and every part around it that cuts off what overflows.
  const inView = (box: Sides, element: Element): Sides | null => {
    let { left, right, top, bottom } = box;
    const cutTo = (edges: Sides) => {
      [left, right] = [Math.max(left, edges.left), Math.min(right, edges.right)];
      [top, bottom] = [Math.max(top, edges.top), Math.min(bottom, edges.bottom)];
    };
    cutTo({ left: 0, top: 0, right: innerWidth, bottom: innerHeight });
    for (let around = element.parentElement; around !== null; around = around.parentElement) {
      if (around !== document.body && getComputedStyle(around).overflow !== "visible") {
        cutTo(around.getBoundingClientRect());
      }
    }
    return right - left > LEAST && bottom - top > LEAST ? { left, right, top, bottom } : null;
  };
  const wordsOf = (element: Element) =>
    (element instanceof HTMLElement ? element.innerText : "").replace(/\s+/g, " ").trim().slice(0, MOST_NAMED);
  const add = (kind: Thing["kind"], named: string, box: Sides, element: Element, look: Look) => {
    const shown = inView(box, element);
    const thing = shown && { kind, named, ...shown, ...look };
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
  const clear = (colour: string) => /^(transparent|rgba\(.*, 0\))$/.test(colour);
  // The fill of `element`, whose box is `box`, and its corners; nothing where it has no fill.
  const filled = (element: Element, box: DOMRect): Look => {
    const look = getComputedStyle(element);
    if (clear(look.backgroundColor) && look.backgroundImage === "none") {
      return {};
    }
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
      fill: look.backgroundImage === "none" ? inHex(look.backgroundColor) : "an image",
      corners: corners.every((corner) => corner === first) ? first : corners,
    };
  };

  // A run of words is all a block holds, over however many lines and pieces, so no piece mid-line counts as an edge.
  const runs = new Map<Element, { words: string; boxes: DOMRect[]; part: Element; most: number }>();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let text = walker.nextNode() as Text | null; text !== null; text = walker.nextNode() as Text | null) {
    const part = text.parentElement;
    if (text.data.trim() === "" || part === null || !live(part)) {
      continue;
    }
    let block = part;
    while (block.parentElement !== null && getComputedStyle(block).display === "inline") {
      block = block.parentElement;
    }
    const range = document.createRange();
    range.selectNodeContents(text);
    const run = runs.get(block) ?? { words: "", boxes: [], part, most: 0 };
    runs.set(block, {
      words: run.words + text.data,
      boxes: [...run.boxes, ...range.getClientRects()],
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
    add("words", words.replace(/\s+/g, " ").trim().slice(0, MOST_NAMED), box, block, { colour });
  }

  const CONTROLS = "button, input, a[href], [role=button]";
  for (const icon of document.querySelectorAll("svg")) {
    if (live(icon)) {
      // An icon says nothing itself, so it is named for the nearest part around it that does.
      let around: Element | null = icon;
      while (around !== null && (around.getAttribute("aria-label") ?? wordsOf(around)) === "") {
        around = around.parentElement;
      }
      const beside = around === null ? "" : (around.getAttribute("aria-label") ?? wordsOf(around));
      const { fill, stroke } = getComputedStyle(icon.querySelector("path") ?? icon);
      const colour = inHex(fill === "none" ? stroke : fill);
      add("icon", `the icon in "${beside}"`, icon.getBoundingClientRect(), icon, { colour });
    }
  }
  const boxesTaken: { readonly box: DOMRect; readonly colour: string; readonly thing: Thing | null }[] = [];
  const same = (one: DOMRect, other: DOMRect) =>
    (["left", "right", "top", "bottom"] as const).every((edge) => Math.abs(one[edge] - other[edge]) < LEAST);
  const within = (one: DOMRect, other: DOMRect) =>
    one.left >= other.left && one.right <= other.right && one.top >= other.top && one.bottom <= other.bottom;
  for (const element of document.querySelectorAll("body *:not(svg, svg *)")) {
    const box = element.getBoundingClientRect();
    // The frosted page around a pop-up, and a place's own background, are the whole screen, not things on it.
    if (!live(element) || (box.width >= innerWidth && box.height >= innerHeight)) {
      continue;
    }
    const { backgroundColor: colour, backgroundImage, boxShadow, borderLeftWidth } = getComputedStyle(element);
    const painted = !clear(colour) || backgroundImage !== "none";
    const edged = boxShadow !== "none" || Number.parseFloat(borderLeftWidth) > 0;
    const look = filled(element, box);
    let thing: Thing | null;
    if (element.matches(CONTROLS)) {
      const named = element.getAttribute("aria-label") ?? wordsOf(element);
      thing = add("control", named, box, element, element.matches(":disabled") ? { ...look, tappable: false } : look);
    } else if (!painted && !edged) {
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
      if (!edged && boxesTaken.some((taken) => taken.colour === colour && within(box, taken.box))) {
        continue;
      }
      thing = add("surface", `the surface holding "${wordsOf(element)}"`, box, element, look);
    }
    boxesTaken.push({ box, colour, thing });
  }
  return things.sort((one, other) => one.top - other.top || one.left - other.left);
}
