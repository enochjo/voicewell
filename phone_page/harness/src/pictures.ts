// Pictures made of HTML, such as a contact sheet, and the folders pictures of Screens are kept in.

import { Buffer } from "node:buffer";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { onAnEmptyPage } from "./phone";
import type { Box } from "./stress_states";

// `name` as part of a file's path, in ASCII lowercase, digits and hyphens, so the shell needs no quotes.
export const plainly = (name: string) =>
  name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

// The folder the pictures of `screen` go in, its reviews' too, made if it isn't there.
export async function folderOf(screen: string): Promise<string> {
  const folder = resolve(`phone_page/shots/${plainly(screen)}`);
  await mkdir(folder, { recursive: true });
  return folder;
}

// `words` to be read as they are in HTML.
export const escaped = (words: string) => words.replace(/[&<>"]/g, (letter) => `&#${letter.charCodeAt(0)};`);
// The PNG `picture`, styled as `look` says.
export const imageOf = (picture: Uint8Array, look: string) =>
  `<img src="data:image/png;base64,${Buffer.from(picture).toString("base64")}" decoding="sync" style="display:block;${look}">`;
// `html` in a box placed at `box`, styled as `look` says.
export const placed = (box: Partial<Box>, look: string, html = "") =>
  `<div style="position:absolute;${Object.entries({ left: box.x, top: box.y, width: box.width, height: box.height })
    .filter(([, size]) => size !== undefined)
    .map(([edge, size]) => `${edge}:${size}px;`)
    .join("")}${look}">${html}</div>`;

// `html` pictured whole, as a PNG, two pixels to a CSS pixel. The picture grows to fit it from `least`, in CSS pixels.
export const pictured = (html: string, least: { readonly width: number; readonly height: number }) =>
  onAnEmptyPage(least, async (page) => {
    await page.setContent(`<!doctype html><body style="margin:0">${html}`);
    // WebKit may otherwise be pictured before it has decoded an image, leaving it out.
    await page.evaluate(() => Promise.all([...document.images].map((image) => image.decode())));
    return await page.screenshot({ fullPage: true });
  });
