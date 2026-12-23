// The picture a design review shows its judging with: the Screen's name, the phone with the marks drawn over it, and
// what each mark says.

import { escaped, imageOf, pictured, placed } from "./pictures";
import type { Sides } from "./reading";
import type { Handset } from "./stress_states";

// What a reviewer judged of a Screen, each mark where it is drawn on the phone, with what it says.
export interface Judging {
  // The lines things stand on, each at one place across the phone, or two for a pair.
  readonly keylines: readonly { readonly at: readonly number[]; readonly says: string }[];
  // What belongs together: a shade round each group of one kind.
  readonly groups: readonly { readonly shades: readonly Sides[]; readonly says: string }[];
  // What looks wrong: things, and the empty space between two, or null.
  readonly wrong: readonly { readonly things: readonly Sides[]; readonly space: Sides | null; readonly says: string }[];
}

// The keylines' colours, in order. None is near orange, which is kept for what looks wrong.
const COLOURS = ["#e6007a", "#0070f3", "#00915a", "#7a3ff2", "#475569"];
const ORANGE = "#f58a00";
const ORANGE_WORDS = "#c26a00";
const ORANGE_WASH = "rgba(245,138,0,0.25)";
// The groups' shades, in order, thin enough to see the Screen through; one kind of group inside another shows darker.
const SHADES = ["rgba(0,112,243,0.16)", "rgba(122,63,242,0.18)", "rgba(0,145,90,0.18)"];
// The most of each that is drawn: a colour each. More keylines are no longer the few a Screen lines up on.
export const MOST = { keylines: COLOURS.length, groups: SHADES.length } as const;

// Room round the phone, over it for the letters, and round a box that marks what looks wrong, all in CSS pixels; guessed.
const AROUND = 28;
const LETTERS = 60;
const LETTER = 16;
const BOX_ROOM = 6;
// How near each other two letters in one row still read apart, as a share of a letter's size; guessed.
const LETTERS_APART = 2 / 3;

const letterOf = (line: number) => String.fromCharCode(65 + line);

// `judging` drawn over `picture`, the whole of `phone` showing `screen`, as a PNG.
export function markedPicture(
  screen: string,
  phone: Handset,
  picture: Uint8Array,
  judging: Judging,
): Promise<Uint8Array> {
  const { width, height } = phone;
  const { keylines, groups, wrong } = judging;
  // Numbered only where there are several, to tell which words are about which box.
  const numbers = wrong.map((_, at) => (wrong.length > 1 ? `${at + 1}` : ""));
  const over = ({ left, top, right, bottom }: Sides, room: number, look: string, html?: string) =>
    placed(
      { x: left - room, y: top - room, width: right - left + 2 * room, height: bottom - top + 2 * room },
      look,
      html,
    );
  const shades = groups.flatMap((group, kind) =>
    group.shades.map((shade) => over(shade, 0, `background:${SHADES[kind]};border-radius:4px;`)),
  );
  const boxes = wrong.flatMap(({ things, space }, at) => {
    const number =
      numbers[at] &&
      `<b style="position:absolute;right:-8px;top:-12px;padding:0 5px;border-radius:9px;background:${ORANGE};color:#fff;font-size:12px">${numbers[at]}</b>`;
    const boxed = `box-sizing:border-box;border:3px solid ${ORANGE};border-radius:8px;`;
    // A space is washed too, as there is nothing in it to see.
    const washed = `box-sizing:border-box;outline:2px solid ${ORANGE};background:${ORANGE_WASH};`;
    return [
      ...things.map((thing) => over(thing, BOX_ROOM, boxed, number)),
      ...(space === null ? [] : [over(space, 0, washed, number)]),
    ];
  });
  const shaded = (kind: number) =>
    `<span style="display:inline-block;width:22px;height:14px;margin-right:6px;vertical-align:-2px;outline:1px solid #ccc;background:${SHADES[kind]}"></span>`;
  const said = [
    ...keylines.map(({ says }, line) => ({ colour: COLOURS[line], html: escaped(`${letterOf(line)} ${says}`) })),
    ...groups.map(({ says }, kind) => ({ colour: "#111", html: shaded(kind) + escaped(says) })),
    ...wrong.map(({ says }, at) => ({
      colour: ORANGE_WORDS,
      html: escaped(`${`Orange ${numbers[at]}`.trim()}, ${says}`),
    })),
    ...(wrong.length === 0 ? [{ colour: "#111", html: "Follows the standards." }] : []),
  ].map(({ colour, html }) => `<div style="color:${colour}">${html}</div>`);
  const page = `<div style="padding:${AROUND}px;font:15px -apple-system,sans-serif;color:#111;background:#fff">
    <div style="font-size:22px;font-weight:700;margin-bottom:${LETTERS}px">${escaped(screen)}</div>
    <div style="position:relative;width:${width}px;height:${height}px;outline:1px solid #ccc">${imageOf(picture, `width:${width}px`)}${shades.join("")}${linesDrawn(keylines, height)}${boxes.join("")}</div>
    <div style="margin-top:14px;line-height:1.6;font-weight:600">${said.join("")}</div>
  </div>`;
  return pictured(page, { width: width + 2 * AROUND, height: 1 });
}

// Each of `keylines` down the phone, `tall` CSS pixels, its letter over it, in the lowest row where it is clear of the letter before it.
function linesDrawn(keylines: Judging["keylines"], tall: number): string {
  const lines = keylines
    .flatMap(({ at }, line) => at.map((x) => ({ x, letter: letterOf(line), colour: COLOURS[line] })))
    .sort((one, other) => one.x - other.x);
  const lastIn: number[] = [];
  return lines
    .map(({ x, letter, colour }) => {
      const free = lastIn.findIndex((last) => x - last > LETTER * LETTERS_APART);
      const row = free === -1 ? lastIn.length : free;
      lastIn[row] = x;
      const up = row * LETTER;
      const lettered = `text-align:center;font-weight:700;color:${colour};`;
      return (
        placed({ x: x - 0.75, y: -up, width: 1.5, height: tall + up }, `background:${colour};`) +
        placed({ x: x - LETTER / 2, y: -up - 1.4 * LETTER, width: LETTER }, lettered, letter)
      );
    })
    .join("");
}
