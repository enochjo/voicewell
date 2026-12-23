// A design review of a Screen, in files: the whole phone pictured and what it shows measured, for the reviewer to judge;
// then the reviewer's marks, drawn on that picture.

import { existsSync } from "node:fs";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { dirname, isAbsolute } from "node:path";
import { markedPicture } from "./marked_picture";
import { judgingOf } from "./marks";
import { type Measured, measuredOn } from "./measurements";
import { inEach } from "./phone";
import { folderOf, imageOf, pictured, placed } from "./pictures";
import { PHONES, STANDARD, surroundingsIn } from "./stress_states";

// The phone every review is of, the owner's screen size.
const PHONE = PHONES[STANDARD.phone];

// The files of the review kept in the folder `review`; the reviewer writes its marks.
const filesIn = (review: string) => ({
  screen: `${review}/screen.txt`,
  picture: `${review}/whole-phone.png`,
  measured: `${review}/measured.json`,
  marks: `${review}/marks.json`,
  marked: `${review}/marked.png`,
});

/** @public Begins a review of `screen` as it opens, in a new folder, so no other review is lost. Gives its files, each by
 * its whole path. */
export async function reviewBegun(
  screen: string,
): Promise<{ readonly picture: string; readonly measured: string; readonly marks: string }> {
  const { given, failed } = await inEach(screen, [STANDARD], async (page) => ({
    shot: await page.screenshot(),
    colour: await page.evaluate(() => window.reading.colourPastItsEnds()),
    measured: await measuredOn(page, PHONE),
  }));
  const [drawn] = given;
  if (drawn === undefined || failed.length > 0) {
    throw new Error(`${screen} can't be drawn: ${failed.join("; ")}`);
  }
  const files = filesIn(await mkdtemp(`${await folderOf(screen)}/review-`));
  await writeFile(files.screen, screen);
  await writeFile(files.picture, await wholePhone(drawn.shot, drawn.colour));
  // A line each, for the reviewer to read.
  const lines = Object.entries(drawn.measured).map(([id, thing]) => `  "${id}": ${JSON.stringify(thing)}`);
  await writeFile(files.measured, `{\n${lines.join(",\n")}\n}\n`);
  return files;
}

// The whole phone, as a PNG: its screen in `colour`, the page's own, with the page `shown` where it sits.
function wholePhone(shown: Uint8Array, colour: string): Promise<Uint8Array> {
  const { width, height, pageTop } = PHONE;
  const hardware = surroundingsIn(STANDARD).hardware.map((part) =>
    placed({ ...part, y: part.y + pageTop }, "background:#000;border-radius:99px;"),
  );
  const page = imageOf(shown, `position:absolute;top:${pageTop}px;width:${width}px`);
  return pictured(
    `<div style="position:relative;width:${width}px;height:${height}px;background:${colour}">${page}${hardware.join("")}</div>`,
    { width, height },
  );
}

/** @public Draws the marks in `marksFile`, the file a review said they go in. Gives the marked picture's file and each
 * finding under its rule's title, or every reason they are refused; the Screen is null where no review is. */
export async function reviewMarked(
  marksFile: string,
): Promise<
  | { readonly screen: string; readonly marked: string; readonly findings: readonly string[] }
  | { readonly screen: string | null; readonly refused: readonly string[] }
> {
  const files = filesIn(dirname(marksFile));
  if (!isAbsolute(marksFile) || marksFile !== files.marks || !existsSync(files.marks) || !existsSync(files.screen)) {
    return { screen: null, refused: [`No marks are written at ${marksFile}: name the whole path draw said.`] };
  }
  const screen = await readFile(files.screen, "utf8");
  const read = async (file: string) => JSON.parse(await readFile(file, "utf8")) as unknown;
  const judged = await judgingOf(await read(marksFile), (await read(files.measured)) as Measured);
  if ("refused" in judged) {
    return { screen, refused: judged.refused };
  }
  const { judging } = judged;
  await writeFile(files.marked, await markedPicture(screen, PHONE, await readFile(files.picture), judging));
  return { screen, marked: files.marked, findings: judging.wrong.map(({ says }) => says) };
}
