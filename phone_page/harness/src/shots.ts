// A Screen drawn: its Shots, one in each Stress state and wherever that is scrolled to, and its contact sheet.

import { readdir, rm, writeFile } from "node:fs/promises";
import { layoutFaults } from "./layout";
import { inEach, settled } from "./phone";
import { escaped, folderOf, imageOf, pictured, plainly } from "./pictures";
import { STATES, type Surroundings, surroundingsIn } from "./stress_states";

interface Shot {
  readonly view: string;
  readonly picture: Uint8Array;
}

/** @public Draws `screen` in every Stress state, in place of its Shots from before. Gives every fault in its layout, each
 * naming its Stress state, and its contact sheet's file. */
export async function screenDrawn(
  screen: string,
): Promise<{ readonly faults: readonly string[]; readonly sheet: string }> {
  const { given, failed } = await inEach(screen, STATES, async (page, state) => {
    const shots: Shot[] = [];
    const shot = async (view: string) => {
      await page.evaluate(coveringDrawn, surroundingsIn(state));
      shots.push({ view, picture: await page.screenshot() });
      await page.evaluate(coveringDrawn, null);
    };
    await shot(state.name);
    const faults = await layoutFaults(page, state);
    for (const to of state.scrolled) {
      if (await page.evaluate(scrolledTo, to)) {
        await settled(page);
        await shot(`${state.name}, scrolled to the ${to}`);
      }
    }
    return { shots, faults: faults.map((fault) => `${state.name}: ${fault}`) };
  });
  const shots = given.flatMap((each) => each.shots);
  const folder = await folderOf(screen);
  // Its reviews are folders in it, and stay.
  const before = (await readdir(folder, { withFileTypes: true })).filter((each) => each.isFile());
  await Promise.all(before.map(({ name }) => rm(`${folder}/${name}`)));
  await Promise.all(shots.map(({ view, picture }) => writeFile(`${folder}/${plainly(view)}.png`, picture)));
  const sheet = `${folder}/contact-sheet.png`;
  await writeFile(sheet, await pictured(sheetOf(screen, shots), { width: 1, height: 1 }));
  return { sheet, faults: [...failed, ...given.flatMap(({ faults }) => faults)] };
}

// How wide a contact sheet is, in CSS pixels, and how tall it draws each Shot, so all of a Screen's fit one look; guessed.
const SHEET_WIDTH = 1_300;
const SHOT_HEIGHT = 440;
// The Shots `shots` of `screen` side by side, each under the name of its view.
function sheetOf(screen: string, shots: readonly Shot[]): string {
  const each = shots.map(
    ({ view, picture }) =>
      `<div style="width:min-content"><div style="height:32px">${escaped(view)}</div>${imageOf(picture, `height:${SHOT_HEIGHT}px;outline:1px solid #ccc`)}</div>`,
  );
  return `<div style="width:${SHEET_WIDTH}px;padding:16px;font:12px/16px -apple-system,sans-serif">
    <div style="font-size:18px;font-weight:700;margin-bottom:12px">${escaped(screen)}</div>
    <div style="display:flex;flex-wrap:wrap;gap:12px">${each.join("")}</div>
  </div>`;
}

// Run in the page: scrolls what scrolls, a box within the page before the page itself, to `to`; false when nothing scrolls.
function scrolledTo(to: "middle" | "bottom"): boolean {
  const [scrolling] = window.reading.scrolling();
  if (scrolling === undefined) {
    return false;
  }
  const room = scrolling.scrollHeight - scrolling.clientHeight;
  scrolling.scrollTop = to === "bottom" ? room : room / 2;
  return true;
}

// Run in the page: draws over everything the parts of the phone that cover it, the home bar black and the keyboard grey;
// null takes them away.
function coveringDrawn(covering: Pick<Surroundings, "hardware" | "keyboard"> | null): void {
  document.querySelector("[data-covering]")?.remove();
  const drawn = document.createElement("div");
  drawn.dataset.covering = "";
  drawn.style.cssText = "position: fixed; inset: 0; pointer-events: none; z-index: 2147483647;";
  const parts = [
    ...(covering?.hardware ?? []).map((part) => ({ part, look: "border-radius: 99px; background: #000;" })),
    ...(covering?.keyboard ? [{ part: covering.keyboard, look: "background: #d1d3d9;" }] : []),
  ];
  for (const { part, look } of parts) {
    const shape = document.createElement("div");
    shape.style.cssText = `position: absolute; left: ${part.x}px; top: ${part.y}px; width: ${part.width}px; height: ${part.height}px; ${look}`;
    drawn.append(shape);
  }
  if (covering !== null) {
    document.body.append(drawn);
  }
}
