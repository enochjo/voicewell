/**
 * The Harness: explores the try page's Scenes, draws every place reached in each Stress state it is given, writes the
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
import { drawEvery, type Glide, type View } from "./drawing";
import { drawingCleared, fileOf, pictureWritten, type Redrawn, redrawnFromNow, timed } from "./drawing_files";
import { type Docked, type Picker, type Reached, reachedFrom, reachedShown, scenesPicked } from "./exploring";
import type { MotionReport } from "./filming";
import { eachAtOnce, type StressState, stateOf } from "./phone";

export type { Glide, View } from "./drawing";
export type { Redrawn } from "./drawing_files";
export type { Docked, Picker, Reached } from "./exploring";
export type { Jump, LoopReport, Measured, MotionReport } from "./filming";
export type { Box, Point, StressState } from "./phone";
export type { CodeShown } from "./views";

/** @public What exploring found, and every place it reached drawn in every Stress state; its pictures are in
 * phone_page/shots. */
export interface Explored {
  /** The Scenes explored; partial if some were left out. */
  readonly scenes: readonly string[];
  readonly partial: boolean;
  /** The try page opened on no Scene, and the first Scene explored picked on it. */
  readonly picker: Picker;
  /** Every place, menu page and pop-up reached, each once, by the first way to it. */
  readonly reached: readonly Reached[];
  /** Every tap made, whether it reached somewhere new or not. */
  readonly tapped: readonly Reached[];
  /** Each Scene's opening waited on until the World set something moving, as it then stood. */
  readonly waited: readonly Reached[];
  /** Every film made, the openings, the taps and the waits, by its name. */
  readonly films: ReadonlyMap<string, MotionReport>;
  /** Each control that takes a drag itself, dragged from each Scene's opening to each corner of the screen. */
  readonly docked: readonly Docked[];
  /** Each place reached, drawn in each Stress state, in each view. */
  readonly views: readonly View[];
  /** Each glide caught as a Scene opens, in each Stress state that catches one. */
  readonly glides: readonly Glide[];
  /** Each file of the Drawing an earlier exploration wrote, written again by this one. */
  readonly redrawn: readonly Redrawn[];
}

/** @public Explores the Scenes named (whole or a start then "*"; all if none) but longest-figures twins, drawing each
 * place reached in each of `states`; fails if a name picks none, or naming the Scene and taps where the page failed. */
export async function explore(named: readonly string[], states: readonly StressState[]): Promise<Explored> {
  await drawingCleared();
  const redrawn = redrawnFromNow();
  const scenes = scenesPicked(named);
  const explored = await timed("exploring", () => reachedFrom(scenes.drawn));
  const drawn = await drawEvery(explored, scenes.drawn, states.map(stateOf));
  return {
    scenes: scenes.drawn,
    partial: scenes.drawn.length < scenes.offered.length,
    picker: explored.picker,
    reached: explored.reached.map(reachedShown),
    tapped: explored.tapped.map(reachedShown),
    waited: explored.waited.map(reachedShown),
    films: explored.films,
    docked: explored.docked,
    ...drawn,
    redrawn: redrawn(),
  };
}

/** @public What the QR code in `view`'s Shot reads as, as a phone's camera reads it, light on dark too; null where none
 * shows or it can't be read. */
export async function codeRead(view: View): Promise<string | null> {
  return view.code === null ? null : await qrReadIn(view.shot, view.code.box, view.code.screenWidth);
}

/** @public One kind of place's contact sheet, by the file name of each of its pages, in order. */
export interface ContactSheet {
  readonly kind: Place["kind"];
  readonly pages: readonly string[];
}

/** @public Writes each kind of place's contact sheet, in pages no taller than about 4,000 pixels: a row of Shots of
 * each place of that kind reached, in every Stress state, then the Filmstrip of each tap or wait that landed there. */
export async function drawingWritten(explored: Explored): Promise<ContactSheet[]> {
  return await timed("writing the contact sheets", () => contactSheetsWritten(explored));
}

// How tall a contact sheet draws each Shot and Filmstrip, in pixels: a third of a phone's screen; guessed.
const SHEET_HEIGHT = 240;
// The tallest a contact sheet's page is drawn, in pixels, so image viewers and agents open it whole; guessed.
const SHEET_PAGE_MOST = 4_000;

// Writes each kind of place's contact sheet in pages, each row named. Each band of a few rows is drawn on a page of
// its own, so a big sheet's pictures are read on many at once, then each page's bands are joined.
async function contactSheetsWritten(explored: Explored): Promise<ContactSheet[]> {
  const room = darkroomOpened();
  const shots = new Map<string, string[]>();
  for (const { place, shot } of explored.views) {
    shots.set(place, [...(shots.get(place) ?? []), shot]);
  }
  const landed = new Map(
    [...explored.reached, ...explored.tapped, ...explored.waited].map(({ film, place }) => [film, place]),
  );
  const row = SHEET_LINE + SHEET_HEIGHT + FILMSTRIP_GAP;
  const pageRows = Math.max(1, Math.floor(SHEET_PAGE_MOST / row));
  const kinds = [...new Set(explored.reached.map(({ place }) => place))];
  const pages = kinds.flatMap((kind) => {
    const places = explored.reached.filter(({ place }) => place === kind);
    const films = [...landed]
      .filter(([, place]) => place === kind)
      .map(([film]) => film)
      .sort();
    const rows = [
      ...places.map((place) => ({ name: place.name, pictures: shots.get(place.name) ?? [] })),
      ...films.map((film) => ({
        name: film,
        pictures: [
          fileOf("Filmstrip", film),
          ...(explored.films.get(film)?.loop === null ? [] : [fileOf("loop's Filmstrip", film)]),
        ],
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
      return await pictureWritten({ kind: "contact sheet", name, scene: null, taps: [] }, sheet.picture);
    },
  );
  return kinds.map((kind) => ({ kind, pages: files.filter((_, page) => pages[page]?.kind === kind) }));
}
