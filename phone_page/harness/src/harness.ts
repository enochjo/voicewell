/**
 * The Harness: tests each Screen the same way, draws it in each Stress state it is given, films each tap, writes the
 * Drawing, reads a QR code drawn, and pictures, measures and marks a Screen for its design review. It holds the finger,
 * the clock, the surroundings and the browser itself, and gives back facts; it judges none of them.
 */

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
import { type LaidOut, screensLaidOut } from "./laid_out";
import { screensListed } from "./opening";
import { eachAtOnce, type StressState, stateOf } from "./phone";
import { type ScreenTested, screensTested } from "./screens";

export { type Changed, type Compared, screensCompared } from "./before_and_after";
export type { ClosingReport } from "./closing";
export type { Named, Pinned, UpAndDown } from "./cut_off";
export { type ReviewFiles, screenMarked, screensForReview } from "./design_review";
export type { Glide, View } from "./drawing";
export type { Redrawn } from "./drawing_files";
export type { Jump, LoopReport, Measured, MotionReport } from "./filming";
export type { LaidOut, SessionMoment, Sits } from "./laid_out";
export { SCREENS } from "./opening";
export type { Box, Point, StressState } from "./phone";
export type { Landing, ScreenTested, Shown } from "./screens";
export { AT_REST, LARGEST_TEXT, SMALLEST_PHONE, STATES } from "./stress_states";
export type { CodeShown } from "./views";

/** @public A Screen drawn: as it was tested, its pictures in phone_page/shots, and how it is laid out on every phone. */
export interface Drawn extends ScreenTested {
  readonly laidOut: readonly LaidOut[];
}

/** @public Tests the Screens `names`, drawing each in each of `states`, those `twice` over again, and laying each out on
 * each of `phones`; gives each in turn once finished, the last once every contact sheet is written. */
export async function* screensDrawn(
  names: readonly string[],
  states: readonly StressState[],
  twice: readonly string[],
  phones: readonly StressState[],
): AsyncGenerator<Drawn> {
  await drawingCleared();
  screensDrawing(names);
  const laidOut = await timed("measuring their layout", () => screensLaidOut(names, phones.map(stateOf)));
  const listed = await timed("opening every Screen", screensListed);
  const tested: ScreenTested[] = [];
  for await (const screen of screensTested(names, states.map(stateOf), twice, listed)) {
    tested.push(screen);
    if (tested.length === names.length) {
      await timed("writing the contact sheets", () => contactSheetsWritten(tested));
    }
    yield { ...screen, laidOut: laidOut.get(screen.name) ?? [] };
  }
}

/** @public What the QR code in `view`'s Shot reads as, as a phone's camera reads it, null where none
 * shows or it can't be read. */
export async function codeRead(view: View): Promise<string | null> {
  return view.code === null ? null : await qrReadIn(view.shot, view.code.box, view.code.screenWidth);
}

// How tall a contact sheet draws each Shot and Filmstrip, in pixels: a third of a phone's screen; guessed.
const SHEET_HEIGHT = 240;
// The tallest a contact sheet's page is drawn, in pixels, so image viewers and agents open it whole; guessed.
const SHEET_PAGE_MOST = 4_000;

// Writes each kind of place's contact sheet in pages, each row named: the Shots of each Screen there, then the Filmstrip
// of each opening, tap or wait that landed there. Each band of a few rows is drawn apart, many at once, then joined.
async function contactSheetsWritten(screens: readonly ScreenTested[]): Promise<void> {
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
  await eachAtOnce(
    pages.map((page, at) => ({ ...page, at })),
    async ({ name, rows, at }) => {
      const its = drawn.filter((_, band) => bands[band]?.page === at);
      const sheet = await room.drawn(bandsJoined, {
        bands: its.map(({ picture }) => room.held(picture)),
        width: Math.max(1, ...its.map(({ gives: width }) => width)),
        height: Math.max(1, rows.length * row),
      });
      await pictureWritten({ kind: "contact sheet", name, screen: null, gesture: null }, sheet.picture);
    },
  );
}
