// The darkroom: pages on the machine's own address that draw pictures from others, the Filmstrips and contact sheets,
// and read the QR code in a Shot. Each picture drawn from is served to them, and each drawn is given back, as bytes, so
// none crosses to a page and back as text.

import { Buffer } from "node:buffer";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import type jsQR from "jsqr";
import type { Page } from "playwright";
import { SHOTS } from "./drawing_files";
import { type Box, browserOpened } from "./phone";

// The QR code reader a picture of the code is read with, in the page, as a script that names itself jsQR.
const QR_READER = "node_modules/jsqr/dist/jsQR.js";
// The gap between a Filmstrip's frames, in CSS pixels; guessed.
export const FILMSTRIP_GAP = 8;

interface Darkroom {
  // Where `picture` is served, once, for a page here to draw from.
  held(picture: Uint8Array): string;
  // Runs `draw` with `given` on a page here, as soon as one is free: it draws a picture from those served, and gives it
  // to the address `to` it is told, giving back what else it gives.
  drawn<Given, Gives>(
    draw: (given: Given & { readonly to: string }) => Promise<Gives>,
    given: Given,
  ): Promise<{ readonly picture: Uint8Array; readonly gives: Gives }>;
  // Runs `look` with `given` on a page here, giving what it gives.
  looked<Given, Gives>(look: (given: Given) => Promise<Gives>, given: Given): Promise<Gives>;
}
let darkroom: Darkroom | undefined;
export function darkroomOpened(): Darkroom {
  darkroom ??= darkroomBuilt();
  return darkroom;
}
function darkroomBuilt(): Darkroom {
  const held = new Map<string, Uint8Array>();
  const given = new Map<string, (picture: Uint8Array) => void>();
  let made = 0;
  const server = createServer((asked, answer) => {
    const path = decodeURIComponent(new URL(asked.url ?? "/", "http://localhost").pathname);
    if (asked.method === "POST") {
      const parts: Uint8Array[] = [];
      asked.on("data", (part) => parts.push(part));
      asked.on("end", () => {
        given.get(path)?.(Buffer.concat(parts));
        given.delete(path);
        answer.writeHead(200).end();
      });
    } else if (path === "/") {
      answer.writeHead(200, { "content-type": "text/html" }).end("<!doctype html>");
    } else if (held.has(path)) {
      answer.writeHead(200, { "content-type": "image/png" }).end(held.get(path));
      held.delete(path);
    } else {
      readFile(`${SHOTS}${path.slice("/shots".length)}`).then(
        (bytes) => answer.writeHead(200, { "content-type": "image/png" }).end(bytes),
        () => answer.writeHead(404).end(),
      );
    }
  });
  const address = new Promise<string>((listening) =>
    server.listen(0, "127.0.0.1", () => listening(`http://127.0.0.1:${(server.address() as AddressInfo).port}`)),
  );
  const context = browserOpened().then((opened) => opened.newContext());
  // Pages free to draw on, each kept for the next drawing.
  const free: Page[] = [];
  const onAPage = async <Gives>(work: (page: Page) => Promise<Gives>) => {
    let page = free.pop();
    if (page === undefined) {
      page = await (await context).newPage();
      await page.goto(`${await address}/`);
      await page.addScriptTag({ path: QR_READER });
    }
    const gives = await work(page);
    free.push(page);
    return gives;
  };
  // A drawing's argument is any of its own, as the page is told it; Playwright's types ask for one it can name.
  const run = <Given, Gives>(page: Page, look: (given: Given) => Promise<Gives>, given: Given) =>
    page.evaluate(look as (given: unknown) => Promise<unknown>, given) as Promise<Gives>;
  return {
    held: (picture) => {
      const path = `/held/${made++}`;
      held.set(path, picture);
      return path;
    },
    drawn: async (draw, args) => {
      const to = `/given/${made++}`;
      const picture = new Promise<Uint8Array>((giving) => given.set(to, giving));
      const gives = await onAPage((page) => run(page, draw, { ...args, to }));
      return { picture: await picture, gives };
    },
    looked: (look, args) => onAPage((page) => run(page, look, args)),
  };
}

// Where the darkroom serves the Shot or Filmstrip `file`, from SHOTS.
export const shotServed = (file: string) => `/shots/${encodeURIComponent(file)}`;

// What the QR code in the Shot `file` says, read from the part of it within `box`, in CSS pixels on a screen `width`
// wide, as a phone's camera reads it, light on dark too; null if it can't be read.
export async function qrReadIn(file: string, box: Box, width: number): Promise<string | null> {
  return await darkroomOpened().looked(
    async ({ shot, box, width }) => {
      const drawn = await createImageBitmap(await (await fetch(shot)).blob());
      // The Shot's pixels per CSS pixel; only the code and room around it is read, as reading a whole screen takes long.
      const scale = drawn.width / width;
      const room = box.width / 4;
      const left = Math.max(0, Math.floor((box.x - room) * scale));
      const top = Math.max(0, Math.floor((box.y - room) * scale));
      const across = Math.min(drawn.width, Math.ceil((box.x + box.width + room) * scale)) - left;
      const down = Math.min(drawn.height, Math.ceil((box.y + box.height + room) * scale)) - top;
      const canvas = new OffscreenCanvas(across, down);
      const look = canvas.getContext("2d");
      if (look === null) {
        throw new Error("A canvas always draws in 2D");
      }
      look.drawImage(drawn, -left, -top);
      const { data } = look.getImageData(0, 0, across, down);
      const found = (window as unknown as { jsQR: typeof jsQR }).jsQR(data, across, down, {
        inversionAttempts: "attemptBoth",
      });
      return found?.data ?? null;
    },
    { shot: shotServed(file), box, width },
  );
}

// Run in the page: the PNG pictures `pictures`, fetched from the page's own origin, side by side, `gap` CSS pixels apart;
// given as a PNG to `to`.
export async function sideBySide({
  pictures,
  gap,
  to,
}: {
  pictures: readonly string[];
  gap: number;
  to: string;
}): Promise<void> {
  const drawn = await Promise.all(
    pictures.map(async (picture) => createImageBitmap(await (await fetch(picture)).blob())),
  );
  const width = drawn.reduce((sum, each) => sum + each.width + gap, -gap);
  const canvas = new OffscreenCanvas(width, Math.max(...drawn.map((each) => each.height)));
  const look = canvas.getContext("2d");
  if (look === null) {
    throw new Error("A canvas always draws in 2D");
  }
  let left = 0;
  for (const each of drawn) {
    look.drawImage(each, left, 0);
    left += each.width + gap;
  }
  await fetch(to, { method: "POST", body: await canvas.convertToBlob({ type: "image/png" }) });
}

// How many rows of a contact sheet one page draws; guessed.
export const SHEET_BAND_ROWS = 2;
// The height of a contact sheet's row's name, in pixels.
export const SHEET_LINE = 16;

// Run in the page: a band of a contact sheet, `rows`, each a name `line` pixels tall over its pictures from the page's
// origin, `height` tall and `gap` apart; given back as a PNG, with the width of its widest row of pictures.
export async function bandDrawn({
  rows,
  line,
  height,
  gap,
  to,
}: {
  rows: readonly { readonly name: string; readonly pictures: readonly string[] }[];
  line: number;
  height: number;
  gap: number;
  to: string;
}): Promise<number> {
  const FONT = "12px sans-serif";
  const drawn = await Promise.all(
    rows.map(async ({ name, pictures }) => ({
      name,
      pictures: await Promise.all(
        pictures.map(async (url) => createImageBitmap(await (await fetch(url)).blob(), { resizeHeight: height })),
      ),
    })),
  );
  const rowWidth = drawn.map(({ pictures }) => pictures.reduce((sum, picture) => sum + picture.width + gap, 0));
  const measured = new OffscreenCanvas(1, 1).getContext("2d");
  if (measured === null) {
    throw new Error("A canvas always draws in 2D");
  }
  measured.font = FONT;
  // Wide enough for each name, overhanging glyphs and all.
  const nameWidth = drawn.map(({ name }) => {
    const { width, actualBoundingBoxRight } = measured.measureText(name);
    return Math.ceil(Math.max(width, actualBoundingBoxRight)) + 2;
  });
  const canvas = new OffscreenCanvas(
    Math.max(1, ...rowWidth, ...nameWidth),
    Math.max(1, drawn.length * (line + height + gap)),
  );
  const look = canvas.getContext("2d");
  if (look === null) {
    throw new Error("A canvas always draws in 2D");
  }
  look.fillStyle = "#fff";
  look.fillRect(0, 0, canvas.width, canvas.height);
  look.font = FONT;
  drawn.forEach(({ name, pictures }, row) => {
    const top = row * (line + height + gap);
    look.fillStyle = "#000";
    look.fillText(name, 0, top + line - 4);
    let left = 0;
    for (const picture of pictures) {
      look.drawImage(picture, left, top + line);
      left += picture.width + gap;
    }
  });
  await fetch(to, { method: "POST", body: await canvas.convertToBlob({ type: "image/png" }) });
  return Math.max(0, ...rowWidth);
}

// Run in the page: `bands`, PNGs fetched from the page's own origin, one under another on a white sheet `width` by
// `height`, each cut to its width; given as a PNG to `to`.
export async function bandsJoined({
  bands,
  width,
  height,
  to,
}: {
  bands: readonly string[];
  width: number;
  height: number;
  to: string;
}): Promise<void> {
  const canvas = new OffscreenCanvas(width, height);
  const look = canvas.getContext("2d");
  if (look === null) {
    throw new Error("A canvas always draws in 2D");
  }
  look.fillStyle = "#fff";
  look.fillRect(0, 0, width, height);
  let top = 0;
  for (const band of bands) {
    const drawn = await createImageBitmap(await (await fetch(band)).blob());
    look.drawImage(drawn, 0, top);
    top += drawn.height;
  }
  await fetch(to, { method: "POST", body: await canvas.convertToBlob({ type: "image/png" }) });
}
