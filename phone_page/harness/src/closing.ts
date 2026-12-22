// How a pop-up closes, as pictured while a gesture closing it is filmed: whether the page shows through it, whether it
// goes blank, whether it goes past its end, and whether what it shrinks into is there before it has gone.

import type { Page } from "playwright";
import { darkroomOpened } from "./darkroom";
import { type Edges, type Picture, STEPS_A_SECOND } from "./phone";

/** @public How a gesture's closing pop-up closed. */
export interface ClosingReport {
  // How far, in CSS pixels, an edge of its shape went past where it ends.
  readonly overshoot: number;
  // How much of what lies under it showed through it at most, of 100, and in which frame.
  readonly seenThrough: { readonly percent: number; readonly frame: number };
  // How much of what is close around its shape it covered at most, of 100, and in which frame.
  readonly spilled: { readonly percent: number; readonly frame: number };
  // How far from its own colour the strongest mark on it stood at least, of 255, and in which frame: a blank one has none.
  readonly faintest: { readonly contrast: number; readonly frame: number };
  // How much of where it ended changed as it went, of 100: what it shrank into popping in.
  readonly poppedIn: number;
}

// How far around a closing pop-up's shape it is looked at, in CSS pixels; guessed.
const AROUND = 24;
// No corner of a pop-up, or of what it shrinks into, is rounder, in CSS pixels.
const ROUNDEST = 24;
// How far in from a rounded corner's edge, in CSS pixels, smoothing still mixes in what is behind; guessed.
const SMOOTHED = 1.5;

// A pop-up closing as a film of it goes on.
export interface Closing {
  // Whether `frame` must be pictured: one of the few in which it is about to go or has just gone.
  needs(frame: number): boolean;
  // Pictures it, if it still shows, as it stands in `frame`.
  pictured(frame: number): Promise<void>;
  // Its report, its shape being at `boxes` frame by frame, undefined once gone, from the film's own `pictures`.
  reported(boxes: readonly (Edges | undefined)[], pictures: ReadonlyMap<number, Picture>): Promise<ClosingReport>;
}

// The pop-up on top that the gesture just made on `page` set closing, null if it closed none.
export async function closingOn(page: Page): Promise<Closing | null> {
  // When each motion of its shape ends, in seconds: it goes as one does.
  const ends = await page.evaluate(() => {
    const shape = [...document.querySelectorAll(".pop-up[data-closing]")].at(-1);
    return shape?.getAnimations().map(({ effect }) => Number(effect?.getComputedTiming().endTime ?? 0) / 1000) ?? [];
  });
  if (ends.length === 0) {
    return null;
  }
  const seen: { frame: number; box: Edges; onBlack: string; onWhite: string }[] = [];
  const { held, looked } = darkroomOpened();
  return {
    needs: (frame) => ends.some((end) => Math.abs(frame - Math.ceil(end * STEPS_A_SECOND) - 0.5) < 2),
    pictured: async (frame) => {
      const box = await page.evaluate(laidOver, "#000");
      if (box === null) {
        return;
      }
      const { width, height } = page.viewportSize() ?? { width: 0, height: 0 };
      const [left, top] = [Math.max(0, Math.floor(box[0]) - AROUND), Math.max(0, Math.floor(box[1]) - AROUND)];
      const clip = {
        x: left,
        y: top,
        width: Math.min(width, Math.ceil(box[2]) + AROUND) - left,
        height: Math.min(height, Math.ceil(box[3]) + AROUND) - top,
      };
      const onBlack = held(await page.screenshot({ scale: "css", clip }));
      await page.evaluate(laidOver, "#fff");
      const onWhite = held(await page.screenshot({ scale: "css", clip }));
      await page.evaluate(laidOver, null);
      seen.push({ frame, box: [box[0] - left, box[1] - top, box[2] - left, box[3] - top], onBlack, onWhite });
    },
    reported: async (boxes, pictures) => {
      const shown = boxes.flatMap((box) => box ?? []) as unknown as number[];
      const [start, end] = [shown.slice(0, 4), shown.slice(-4)];
      const past = shown.map((edge, at) => {
        const to = end[at % 4] ?? 0;
        return (edge - to) * Math.sign(to - (start[at % 4] ?? 0));
      });
      const gone = boxes.findLastIndex((box) => box !== undefined) + 1;
      const after = [...pictures.keys()].filter((frame) => frame >= gone).sort((a, b) => a - b)[0];
      const [going, settled] = [pictures.get(gone - 1), pictures.get(after ?? -1)];
      if (going === undefined || settled === undefined) {
        throw new Error("a closing pop-up is pictured as it goes and once gone");
      }
      const looks = await looked(looksOf, { seen, roundest: ROUNDEST, smoothed: SMOOTHED });
      const poppedIn = await looked(changedWithin, {
        going: held(going),
        settled: held(settled),
        box: end as unknown as Edges,
        roundest: ROUNDEST,
        smoothed: SMOOTHED,
      });
      const most = looks.reduce((top, each) => (each.through > top.through ? each : top));
      const widest = looks.reduce((top, each) => (each.spilled > top.spilled ? each : top));
      const least = looks.reduce((low, each) => (each.contrast < low.contrast ? each : low));
      return {
        overshoot: Math.round(Math.max(0, ...past) * 100) / 100,
        seenThrough: { percent: Math.round(most.through * 100), frame: most.frame },
        spilled: { percent: Math.round(widest.spilled * 100), frame: widest.frame },
        faintest: { contrast: least.contrast, frame: least.frame },
        poppedIn: Math.round(poppedIn * 1000) / 10,
      };
    },
  };
}

// Run in the page: lays a sheet of `colour` under the closing pop-up on top and its layers, over all else but the menu's button, in place
// of any laid before, or none if null; gives where the pop-up is, null if it has gone.
function laidOver(colour: string | null): Edges | null {
  document.querySelector("[data-sheet]")?.remove();
  const shape = [...document.querySelectorAll(".pop-up[data-closing]")].at(-1);
  if (shape === undefined) {
    return null;
  }
  if (colour !== null) {
    const sheet = document.createElement("div");
    sheet.dataset.sheet = "";
    sheet.style.cssText = `position: fixed; inset: 0; z-index: var(--layer-pop-up); background: ${colour};`;
    const layers = shape.previousElementSibling;
    (layers?.matches(".pop-up-closing") ? layers : shape).before(sheet);
  }
  const { left, top, right, bottom } = shape.getBoundingClientRect();
  return [left, top, right, bottom];
}

// Run in the darkroom: of a pop-up pictured at `box` over black and over white, how much shows through it where most does
// and how much around it it covers, of 1, and how far its strongest mark is from its commonest colour.
async function looksOf({
  seen,
  roundest,
  smoothed,
}: {
  seen: readonly { frame: number; box: Edges; onBlack: string; onWhite: string }[];
  roundest: number;
  smoothed: number;
}): Promise<{ frame: number; through: number; spilled: number; contrast: number }[]> {
  const pixelsOf = async (picture: string) => {
    const drawn = await createImageBitmap(await (await fetch(picture)).blob());
    const look = new OffscreenCanvas(drawn.width, drawn.height).getContext("2d");
    if (look === null) {
      throw new Error("A canvas always draws in 2D");
    }
    look.drawImage(drawn, 0, 0);
    return look.getImageData(0, 0, drawn.width, drawn.height);
  };
  return await Promise.all(
    seen.map(async ({ frame, box: [left, top, right, bottom], onBlack, onWhite }) => {
      const [black, white] = await Promise.all([pixelsOf(onBlack), pixelsOf(onWhite)]);
      const round = Math.min(roundest, (right - left) / 2, (bottom - top) / 2);
      const inside: number[] = [];
      const through = (at: number) =>
        Math.max(...[0, 1, 2].map((channel) => (white.data[at + channel] ?? 0) - (black.data[at + channel] ?? 0))) /
        255;
      let [around, covered] = [0, 0];
      for (let y = 0; y < white.height; y++) {
        for (let x = 0; x < white.width; x++) {
          const across = Math.max(left + round - x - 0.5, x + 0.5 - right + round, 0);
          const down = Math.max(top + round - y - 0.5, y + 0.5 - bottom + round, 0);
          if (Math.hypot(across, down) <= round - smoothed) {
            inside.push((y * white.width + x) * 4);
          } else if (x + 0.5 < left - 1 || x + 0.5 > right + 1 || y + 0.5 < top - 1 || y + 0.5 > bottom + 1) {
            around++;
            covered += through((y * white.width + x) * 4) < 0.5 ? 1 : 0;
          }
        }
      }
      const colours = new Map<number, number>();
      let most = 0;
      for (const at of inside) {
        most = Math.max(most, through(at));
        const colour = ((white.data[at] ?? 0) << 16) | ((white.data[at + 1] ?? 0) << 8) | (white.data[at + 2] ?? 0);
        colours.set(colour, (colours.get(colour) ?? 0) + 1);
      }
      const [own = 0] = [...colours].reduce((top, each) => (each[1] > top[1] ? each : top), [0, 0]);
      const apart = (colour: number) =>
        Math.max(...[16, 8, 0].map((by) => Math.abs(((colour >> by) & 255) - ((own >> by) & 255))));
      return {
        frame,
        through: most,
        spilled: covered / Math.max(1, around),
        contrast: Math.max(0, ...[...colours.keys()].map(apart)),
      };
    }),
  );
}

// Run in the darkroom: how much of `box`, within its rounded corners, past which the page under it shows, differs between
// two pictures of the screen, of 1, by more than smoothing does.
async function changedWithin({
  going,
  settled,
  box: [left, top, right, bottom],
  roundest,
  smoothed,
}: {
  going: string;
  settled: string;
  box: Edges;
  roundest: number;
  smoothed: number;
}): Promise<number> {
  const DIFFERS = 24;
  const [x, y] = [Math.round(left), Math.round(top)];
  const [width, height] = [Math.round(right) - x, Math.round(bottom) - y];
  const [one, other] = await Promise.all(
    [going, settled].map(async (picture) => {
      const look = new OffscreenCanvas(width, height).getContext("2d");
      if (look === null) {
        throw new Error("A canvas always draws in 2D");
      }
      look.drawImage(await createImageBitmap(await (await fetch(picture)).blob()), -x, -y);
      return look.getImageData(0, 0, width, height).data;
    }),
  );
  const round = Math.min(roundest, width / 2, height / 2);
  let changed = 0;
  for (let at = 0; at < width * height * 4; at += 4) {
    const [column, row] = [(at / 4) % width, Math.floor(at / 4 / width)];
    const across = Math.max(round - column - 0.5, column + 0.5 - width + round, 0);
    const down = Math.max(round - row - 0.5, row + 0.5 - height + round, 0);
    if (Math.hypot(across, down) > round - smoothed) {
      continue;
    }
    const by = [0, 1, 2].map((channel) => Math.abs((one?.[at + channel] ?? 0) - (other?.[at + channel] ?? 0)));
    changed += Math.max(...by) > DIFFERS ? 1 : 0;
  }
  return changed / (width * height);
}
