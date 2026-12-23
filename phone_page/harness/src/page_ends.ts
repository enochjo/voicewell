// The rules about the page's two ends, where Safari's controls start (ADR 0194). What scrolls with the page shows on under
// them. What is pinned to the screen is cut off there, its shadow too.

import { over, ROUNDING, type Rule } from "./rule";
import { surroundingsIn } from "./stress_states";

// Nothing pinned to the screen, nor its shadow, crosses an end of the page.
export const nothingPinnedIsCutOff: Rule = async (page, state) => {
  const { height } = surroundingsIn(state);
  return (await page.evaluate(pinnedParts, BLURS_SEEN)).flatMap(({ what, top, bottom }) => [
    ...over(-top, ROUNDING, `${what}, or its shadow, is cut off above the page`),
    ...over(bottom - height, ROUNDING, `${what}, or its shadow, is cut off at Safari's controls`),
  ]);
};

// A place's words show right up to both ends as they scroll past.
export const placesReachBothEnds: Rule = async (page) => {
  const short = await page.evaluate(stopsShort);
  return [
    ...over(short.top, 0, "the place, scrolled partway, stops short of the page's top"),
    ...over(short.bottom, 0, "the place, scrolled partway, stops short of the page's bottom"),
  ];
};

// How much, in any colour channel out of 255, a colour may differ from another as it is rounded.
const SAME_COLOUR = 2;
// With something open over the page, its dimming goes on past both ends: the page's margin, which holds nothing else, is
// the colour the page shows past them.
export const dimmingRunsPastBothEnds: Rule = async (page) => {
  const height = await page.evaluate(() => (window.reading.openOver() === null ? null : innerHeight));
  if (height === null) {
    return [];
  }
  const margin = await page.screenshot({ clip: { x: 1, y: 0, width: 1, height } });
  const changes = await page.evaluate(async (png) => {
    const { data: its } = await window.reading.coloursOf(png);
    const look = new OffscreenCanvas(1, 1).getContext("2d") as OffscreenCanvasRenderingContext2D;
    look.fillStyle = window.reading.colourPastItsEnds();
    look.fillRect(0, 0, 1, 1);
    const { data: past } = look.getImageData(0, 0, 1, 1);
    const [top, bottom] = [its.slice(0, past.length), its.slice(-past.length)];
    return Math.max(
      ...past.map((channel, at) => Math.max(...[top, bottom].map((end) => Math.abs(channel - (end[at] ?? 0))))),
    );
  }, margin.toString("base64"));
  return over(changes, SAME_COLOUR, "past its ends the page is another colour, so its dimming stops in a line");
};

// How far past its edge a shadow shows, in blurs. A blur is two deviations of the bell curve it fades along,
// which leaves a faint step; at two and a half, 0.6% is left, a quarter of a step of a screen's 255 for the page's shadow.
const BLURS_SEEN = 1.25;

// Run in the page: each part pinned to the screen, and how far up and down it and the shadows it casts show. A box counts
// as a pixel past its edge, as an edge just at the page's end is a hard line too. What a box inside it cuts off isn't counted.
function pinnedParts(blursSeen: number) {
  const { live, filled, pinned, ownWords, cutTo, classed } = window.reading;
  // How far past the box of `element` it shows, up and down: a pixel, and each shadow. A box-shadow gives its blur, then
  // its spread; a drop-shadow, half its blur.
  const reaches = (element: Element) => {
    const { boxShadow, filter } = getComputedStyle(element);
    const lengths = (shadow: string) => [...shadow.matchAll(/(-?[\d.]+)px/g)].map(([, length]) => Number(length));
    const shadows = [
      ...boxShadow
        .split(/,(?![^(]*\))/)
        .filter((shadow) => shadow !== "none" && !shadow.includes("inset"))
        .map(lengths)
        .map(([, down = 0, blur = 0, spread = 0]) => ({ down, past: spread + blursSeen * blur })),
      ...[...filter.matchAll(/drop-shadow\((?:[^()]|\([^()]*\))*\)/g)]
        .map(([shadow]) => lengths(shadow))
        .map(([, down = 0, halfBlur = 0]) => ({ down, past: blursSeen * 2 * halfBlur })),
    ];
    return filled(element) || ownWords(element).length > 0 ? [{ down: 0, past: 1 }, ...shadows] : shadows;
  };
  const roots = [...document.querySelectorAll("body *")].filter(
    (element) => pinned(element) && !pinned(element.parentElement) && live(element),
  );
  return roots.flatMap((root) => {
    const shown = [root, ...root.querySelectorAll("*")].filter(live).flatMap((part) => {
      const box = part.getBoundingClientRect();
      // As far as the boxes around it let it show, but for the root, which may itself cut it off at the page's end.
      const { top: from, bottom: to } = cutTo(part, root);
      return reaches(part)
        .map(
          ({ down, past }) => [Math.max(from, box.top + down - past), Math.min(to, box.bottom + down + past)] as const,
        )
        .filter(([top, bottom]) => top < bottom);
    });
    return shown.length === 0
      ? []
      : [
          {
            what: classed(root),
            top: Math.min(...shown.map(([top]) => top)),
            bottom: Math.max(...shown.map(([, bottom]) => bottom)),
          },
        ];
  });
}

// Run in the page: how far short of each end of the page the place's words stop showing. It scrolls a line of words to each
// end and looks for what covers it. None where no line can get there, or with something open over the place.
function stopsShort(): { readonly top: number; readonly bottom: number } {
  const { filled, words, linesOf, pinned, allFound, openOver } = window.reading;
  const page = document.documentElement;
  const room = page.scrollHeight - innerHeight;
  if (openOver() !== null) {
    return { top: 0, bottom: 0 };
  }
  const was = scrollY;
  // The middle of each line of words, as far down as it would be with the page scrolled to its start.
  const lines = words()
    .filter(({ holder }) => !pinned(holder))
    .flatMap(({ text, holder }) =>
      linesOf(text).map(({ left, top, width, height }) => ({
        holder,
        x: left + width / 2,
        y: Math.round(was + top + height / 2),
      })),
    );
  // How far in it is looked for, in CSS pixels: past the height of any strip that might cover an end; guessed.
  const TALLEST_STRIP = 100;
  // How far short of the row `end` of the page its words stop, looked for `inwards` from there, 1 down or -1 up.
  const shortOf = (end: number, inwards: 1 | -1) => {
    const [line] = lines
      .filter(({ y }) => y - end > 0 && y - end < room)
      .sort((one, other) => Math.abs(one.y - end - room / 2) - Math.abs(other.y - end - room / 2));
    if (line === undefined) {
      return 0;
    }
    const shows = (short: number) => {
      page.scrollTop = line.y - end - inwards * short;
      const seen = document
        .elementsFromPoint(line.x, line.y - page.scrollTop)
        .find((element) => line.holder.contains(element) || filled(element));
      return line.holder.contains(seen ?? null);
    };
    let short = 0;
    while (short < TALLEST_STRIP && !shows(short)) {
      short += 1;
    }
    return short;
  };
  const short = allFound(() => ({ top: shortOf(0, 1), bottom: shortOf(innerHeight - 1, -1) }));
  page.scrollTop = was;
  return short;
}
