/**
 * The Harness: tests each Screen the same way, draws it in each Stress state it is given, films each tap, writes the
 * Drawing, and reads a QR code drawn. It holds the finger, the clock, the surroundings and the browser itself, and gives
 * back facts; it judges none of them.
 */

import type { Place } from "../../page/src/pure_piece";
import {
  bandDrawn,
  bandsJoined,
  darkroomOpened,
  FILMSTRIP_GAP,
  qrReadIn,
  SHEET_BAND_ROWS,
  SHEET_LINE,
  shotServed,
} from "./darkroom";
import type { View } from "./drawing";
import { drawingCleared, fileOf, pictureWritten, screensDrawing, timed } from "./drawing_files";
import { finger } from "./filming";
import { type LaidOut, screensLaidOut } from "./laid_out";
import { looked } from "./looking";
import { SCREENS, screensListed } from "./opening";
import { eachAtOnce, FILMED, NO_SCENE, onPage, type StressState, settled, stateOf, tryPage } from "./phone";
import { type ScreenTested, type Shown, screensTested, shownBy } from "./screens";

export { beforeAndAfter } from "./before_and_after";
export type { ClosingReport } from "./closing";
export type { Glide, View } from "./drawing";
export type { Redrawn } from "./drawing_files";
export type { Jump, LoopReport, Measured, MotionReport } from "./filming";
export type { LaidOut } from "./laid_out";
export { SCREENS, screensNamed } from "./opening";
export type { Box, Point, StressState } from "./phone";
export type { Landing, ScreenTested, Shown } from "./screens";
export { AT_REST, LARGEST_TEXT, SMALLEST_PHONE, STATES } from "./stress_states";
export type { CodeShown } from "./views";

/** @public A Drawing made: what every Screen on the list shows as it opens, by name, whichever were tested; and each
 * Screen tested, its pictures in phone_page/shots, with how it is laid out on every phone, and the contact sheets. */
export interface Drawn {
  readonly listed: ReadonlyMap<string, Shown>;
  readonly screens: ReadonlyMap<string, ScreenTested>;
  readonly laidOut: ReadonlyMap<string, readonly LaidOut[]>;
  readonly sheets: readonly ContactSheet[];
}

/** @public Tests the Screens `names`, drawing each in each of `states`, those `twice` all over again on pages loaded
 * for them, and measuring how each is laid out on each of `phones`. Fails if any Screen on the list can't be opened. */
export async function screensDrawn(
  names: readonly string[],
  states: readonly StressState[],
  twice: readonly string[],
  phones: readonly StressState[],
): Promise<Drawn> {
  await drawingCleared();
  screensDrawing(names, SCREENS);
  const listed = await timed("opening every Screen", screensListed);
  const screens = await timed("testing the Screens", () => screensTested(names, states.map(stateOf), twice, listed));
  return {
    listed: new Map([...listed].map(([name, look]) => [name, shownBy(look)])),
    screens: new Map(screens.map((screen) => [screen.name, screen])),
    laidOut: await timed("measuring their layout", () => screensLaidOut(names, phones.map(stateOf))),
    sheets: await timed("writing the contact sheets", () => contactSheetsWritten(screens)),
  };
}

// The page's styles, and how many milliseconds late they reach a page, as on a slow phone.
const STYLES = "**/*.css";
const STYLES_LATE = 100;

/** @public The try page opened on no Scene, and the row `picked` on it tapped: every Scene its picker offers, by name;
 * the one the page then opened; what it shows once still; and whether a page loaded at that Scene's address, its styles
 * late, draws the same. */
export interface Picker {
  readonly offered: readonly string[];
  readonly opened: string | null;
  readonly shown: Shown;
  readonly addressedAlike: boolean;
}
/** @public Opens the try page on its picker and picks `picked`. */
export async function pickerTried(picked: string): Promise<Picker> {
  return await onPage(FILMED, "the picker", async (page, gestures) => {
    await page.goto(tryPage(NO_SCENE));
    await settled(page);
    const offered = await page.getByRole("button").allTextContents();
    const row = page.getByRole("button", { name: picked, exact: true });
    gestures.push(`tap ${picked}`);
    await row.scrollIntoViewIfNeeded();
    const box = await row.boundingBox();
    if (box === null) {
      throw new Error("a row scrolled into view is drawn");
    }
    await Promise.all([
      page.waitForURL(tryPage(picked)),
      finger.tap(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }),
    ]);
    await settled(page);
    const opened = new URL(page.url()).searchParams.get("scene");
    const [picture, shown] = [await page.screenshot(), shownBy(await looked(page))];
    await page.route(STYLES, async (route) => {
      await new Promise((late) => setTimeout(late, STYLES_LATE));
      await route.fallback();
    });
    gestures.push("load its address");
    await page.goto(tryPage(picked));
    await settled(page);
    await page.unroute(STYLES);
    return { offered, opened, shown, addressedAlike: picture.equals(await page.screenshot()) };
  });
}

/** @public What the QR code in `view`'s Shot reads as, as a phone's camera reads it, null where none
 * shows or it can't be read. */
export async function codeRead(view: View): Promise<string | null> {
  return view.code === null ? null : await qrReadIn(view.shot, view.code.box, view.code.screenWidth);
}

/** @public One kind of place's contact sheet, by the file name of each of its pages, in order. */
export interface ContactSheet {
  readonly kind: Place["kind"];
  readonly pages: readonly string[];
}

// How tall a contact sheet draws each Shot and Filmstrip, in pixels: a third of a phone's screen; guessed.
const SHEET_HEIGHT = 240;
// The tallest a contact sheet's page is drawn, in pixels, so image viewers and agents open it whole; guessed.
const SHEET_PAGE_MOST = 4_000;

// Writes each kind of place's contact sheet in pages, each row named: the Shots of each Screen there, then the Filmstrip
// of each opening, tap or wait that landed there. Each band of a few rows is drawn apart, many at once, then joined.
async function contactSheetsWritten(screens: readonly ScreenTested[]): Promise<ContactSheet[]> {
  const room = darkroomOpened();
  // Each film, by name, where it landed, and whether it has its loop's Filmstrip too.
  const films = screens.flatMap(({ shown, landings, films }) =>
    [...films].map(([film, { loop }]) => ({
      film,
      looped: loop !== null,
      place: landings.find((landing) => landing.film === film)?.shown.place ?? shown.place,
    })),
  );
  const row = SHEET_LINE + SHEET_HEIGHT + FILMSTRIP_GAP;
  const pageRows = Math.max(1, Math.floor(SHEET_PAGE_MOST / row));
  const kinds = [...new Set([...screens.map(({ shown }) => shown.place), ...films.map(({ place }) => place)])];
  const pages = kinds.flatMap((kind) => {
    const rows = [
      ...screens
        .filter(({ shown, views }) => shown.place === kind && views.length > 0)
        .map(({ name, views }) => ({ name, pictures: views.map(({ shot }) => shot) })),
      ...films
        .filter(({ place }) => place === kind)
        .map(({ film, looped }) => ({
          name: film,
          pictures: [fileOf("Filmstrip", film), ...(looped ? [fileOf("loop's Filmstrip", film)] : [])],
        })),
    ].map(({ name, pictures }) => ({ name, pictures: pictures.map(shotServed) }));
    return Array.from({ length: Math.ceil(rows.length / pageRows) }, (_, page) => ({
      kind,
      name: `${kind}, page ${page + 1}`,
      rows: rows.slice(page * pageRows, (page + 1) * pageRows),
    }));
  });
  const bands = pages.flatMap(({ rows }, page) =>
    Array.from({ length: Math.ceil(rows.length / SHEET_BAND_ROWS) }, (_, band) => ({
      page,
      rows: rows.slice(band * SHEET_BAND_ROWS, (band + 1) * SHEET_BAND_ROWS),
    })),
  );
  const drawn = await eachAtOnce(bands, ({ rows }) =>
    room.drawn(bandDrawn, { rows, line: SHEET_LINE, height: SHEET_HEIGHT, gap: FILMSTRIP_GAP }),
  );
  const files = await eachAtOnce(
    pages.map((page, at) => ({ ...page, at })),
    async ({ name, rows, at }) => {
      const its = drawn.filter((_, band) => bands[band]?.page === at);
      const sheet = await room.drawn(bandsJoined, {
        bands: its.map(({ picture }) => room.held(picture)),
        width: Math.max(1, ...its.map(({ gives: width }) => width)),
        height: Math.max(1, rows.length * row),
      });
      return await pictureWritten({ kind: "contact sheet", name, screen: null, gesture: null }, sheet.picture);
    },
  );
  return kinds.map((kind) => ({ kind, pages: files.filter((_, page) => pages[page]?.kind === kind) }));
}
