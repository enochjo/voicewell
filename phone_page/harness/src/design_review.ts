// What the design reviewer judges a Screen by, and shows its judging with: the whole phone pictured, what is measured
// on it, and the marked picture. Each mark names measured things, never a place, so none can stand where nothing does,
// and each fault names a written rule. What is wrong is the reviewer's to say.
//
// A new kind of mark is a new list in Marks, checked in `refusals` and drawn in `markedPage`.

import { Buffer } from "node:buffer";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { plainly } from "./drawing_files";
import { directly } from "./opening";
import { type Box, browserOpened, coveringIn, eachAtOnce, onPage, pageOnScreen, settled, stateOf } from "./phone";
import { AT_REST } from "./stress_states";
import { type Sides, type Thing, thingsShown } from "./things";

// Where the pictures, measurements and marks go; the Harness runs from the repository's root.
const FOLDER = "phone_page/design-review";
const STANDARDS = "DESIGN_STANDARDS.md";
// The owner's screen size at the default text size, pictured two pixels to a CSS pixel, which an agent opens whole.
const STATE = { ...stateOf(AT_REST), pixels: 2 as const };

/** @public Where one Screen's files are, from the repository's root: the whole phone pictured; what is measured on it; the
 * marks the reviewer writes; and the marked picture made from them. */
export interface ReviewFiles {
  readonly picture: string;
  readonly measured: string;
  readonly marks: string;
  readonly marked: string;
}
const filesOf = (screen: string): ReviewFiles => {
  const its = `${FOLDER}/${plainly(screen)}`;
  return {
    picture: `${its}.png`,
    measured: `${its}.measured.json`,
    marks: `${its}.marks.json`,
    marked: `${its}.marked.png`,
  };
};

type Side = "left" | "right" | "top" | "bottom";
// The marks a reviewer writes for one Screen, naming things by their ids in what was measured, and edges by a thing's id
// and side, such as "words-3.left".
interface Marks {
  // Each keyline, lettered in this order: the left and right edges standing on it, and what it is, in plain words. One
  // with both is drawn as two lines with one letter.
  readonly keylines: readonly { readonly edges: readonly string[]; readonly says: string }[];
  // What belongs together, one entry for each kind of group: the things in each group of that kind, and what one is.
  readonly groups: readonly { readonly each: readonly (readonly string[])[]; readonly says: string }[];
  // What looks wrong, each boxed in orange: the things, or the space between two edges, or both; the title of the rule
  // they break; and why, in plain words.
  readonly wrong: readonly {
    readonly things?: readonly string[];
    readonly between?: readonly [string, string];
    readonly rule: string;
    readonly says: string;
  }[];
}
type Measured = Readonly<Record<string, Thing>>;

/** @public Pictures each of `screens` as it opens, on the whole phone, and measures what it shows, in place of every
 * file of their last review; gives where each one's files are. */
export async function screensForReview(screens: readonly string[]): Promise<ReadonlyMap<string, ReviewFiles>> {
  await mkdir(FOLDER, { recursive: true });
  await eachAtOnce(screens, async (screen) => {
    const files = filesOf(screen);
    await Promise.all(Object.values(files).map((file: string) => rm(file, { force: true })));
    const { page, colour, things } = await onPage(STATE, screen, async (page) => {
      await directly(page, screen);
      await settled(page);
      return {
        page: await page.screenshot(),
        colour: await page.evaluate(() => getComputedStyle(document.body).backgroundColor),
        things: await page.evaluate(thingsShown),
      };
    });
    await writeFile(files.picture, await pictured(phonePage(page, colour), STATE.phone));
    const { top } = pageOnScreen(STATE);
    const counted = new Map<string, number>();
    const lines = things.map((thing) => {
      const count = (counted.get(thing.kind) ?? 0) + 1;
      counted.set(thing.kind, count);
      const { kind: _, ...said } = { ...thing, top: thing.top + top, bottom: thing.bottom + top };
      const rounded = JSON.stringify(said, (_, value) =>
        typeof value === "number" ? Math.round(value * 10) / 10 : value,
      );
      return `  "${thing.kind}-${count}": ${rounded}`;
    });
    const { width } = STATE.phone;
    const whole = { named: "the page", left: 0, right: width, top, bottom: pageOnScreen(STATE).bottom };
    await writeFile(files.measured, `{\n${[`  "page": ${JSON.stringify(whole)}`, ...lines].join(",\n")}\n}\n`);
  });
  return new Map(screens.map((screen) => [screen, filesOf(screen)]));
}

/** @public Draws the marks written for `screen` over its picture; gives the marked picture's file and the findings on it,
 * each under its rule's title, or, drawing nothing, every reason a mark is refused. */
export async function screenMarked(
  screen: string,
): Promise<
  { readonly marked: string; readonly findings: readonly string[] } | { readonly refused: readonly string[] }
> {
  const files = filesOf(screen);
  const read = async (file: string) => JSON.parse(await readFile(file, "utf8")) as unknown;
  const measured = (await read(files.measured)) as Measured;
  const written = await read(files.marks);
  // Each rule's title, and how it is shown.
  const rules = new Map(
    [...(await readFile(STANDARDS, "utf8")).matchAll(/^(★ )?\*\*(.+?)\.?\*\*/gm)].map(([, star = "", title = ""]) => [
      title,
      star + title,
    ]),
  );
  const misshapen = shapeRefusals(written);
  if (misshapen.length > 0) {
    return { refused: misshapen };
  }
  const marks = written as Marks;
  const refused = refusals(marks, measured, rules);
  if (refused.length > 0) {
    return { refused };
  }
  const findings = marks.wrong.map(({ rule, says }) => `${rules.get(rule)}: ${says}`);
  const page = markedPage(screen, await readFile(files.picture), marks, measured, findings);
  await writeFile(files.marked, await pictured(page, { width: STATE.phone.width + 2 * AROUND, height: 1 }));
  return { marked: files.marked, findings };
}

// The keylines' colours, in order, none near orange, which is kept for what looks wrong; more lines than these are no
// longer the few a Screen lines up on.
const COLOURS = ["#e6007a", "#0070f3", "#00915a", "#7a3ff2", "#475569"];
const ORANGE = "#f58a00";
const ORANGE_WORDS = "#c26a00";
const ORANGE_WASH = "rgba(245,138,0,0.25)";
// The groups' shades, in order, thin enough to see the Screen through; one kind of group inside another shows darker.
const SHADES = ["rgba(0,112,243,0.16)", "rgba(122,63,242,0.18)", "rgba(0,145,90,0.18)"];
// How far apart, in CSS pixels, two edges may be and still stand on one line, as rounding may leave them; guessed.
const ON_THE_LINE = 0.5;

// The thing and side the edge `named` is of, such as "words-3.left"; null if nothing measured has it.
function edgeOf(named: string, measured: Measured): { id: string; thing: Thing; side: Side } | null {
  const [id = "", side] = named.split(".");
  const thing = measured[id];
  const sides: readonly (string | undefined)[] = ["left", "right", "top", "bottom"] satisfies Side[];
  return thing !== undefined && sides.includes(side) ? { id, thing, side: side as Side } : null;
}

// Whether `thing` is a control that shows only by what is on it, so nobody sees its edges.
const showsNoShape = (thing: Thing | undefined) => thing?.kind === "control" && thing.fill === undefined;

const upright = (side: Side) => side === "left" || side === "right";

// The least box round all of `things`.
const around = (things: readonly Thing[]): Sides => ({
  left: Math.min(...things.map(({ left }) => left)),
  right: Math.max(...things.map(({ right }) => right)),
  top: Math.min(...things.map(({ top }) => top)),
  bottom: Math.max(...things.map(({ bottom }) => bottom)),
});
const inside = (one: Sides, other: Sides) =>
  one.left >= other.left && one.right <= other.right && one.top >= other.top && one.bottom <= other.bottom;
const apart = (one: Sides, other: Sides) =>
  one.left >= other.right || one.right <= other.left || one.top >= other.bottom || one.bottom <= other.top;

// The space between two edges, as wide or tall as the narrower of the things they are of; null if there is none, as the
// two don't face each other across it.
function spaceBetween(from: string, to: string, measured: Measured): Sides | null {
  const [one, other] = [edgeOf(from, measured), edgeOf(to, measured)];
  if (one === null || other === null || upright(one.side) !== upright(other.side)) {
    return null;
  }
  const across = upright(one.side);
  const [start, end] = [one.thing[one.side], other.thing[other.side]].sort((a, b) => a - b) as [number, number];
  const space = across
    ? {
        left: start,
        right: end,
        top: Math.max(one.thing.top, other.thing.top),
        bottom: Math.min(one.thing.bottom, other.thing.bottom),
      }
    : {
        left: Math.max(one.thing.left, other.thing.left),
        right: Math.min(one.thing.right, other.thing.right),
        top: start,
        bottom: end,
      };
  return space.right > space.left && space.bottom > space.top ? space : null;
}

// Where the keyline over `edges` stands: at its first left edge, its first right edge, or both.
const standsAt = (edges: readonly string[], measured: Measured) =>
  (["left", "right"] as const).flatMap((side) => {
    const first = edges.map((edge) => edgeOf(edge, measured)).find((edge) => edge?.side === side);
    return first ? [{ side, at: first.thing[side], from: first.id }] : [];
  });

// What each mark in each of Marks's lists always has, and which of it is a list.
const PARTS = {
  keylines: { edges: "list", says: "words" },
  groups: { each: "list", says: "words" },
  wrong: { rule: "words", says: "words" },
} as const satisfies Record<keyof Marks, Readonly<Record<string, "list" | "words">>>;

// Every way what a reviewer wrote isn't Marks, each saying what to add.
function shapeRefusals(written: unknown): string[] {
  const held = (written ?? {}) as Readonly<Record<string, unknown>>;
  return Object.entries(PARTS).flatMap(([list, parts]) => {
    const marks = held[list];
    if (!Array.isArray(marks)) {
      return [`There is no list "${list}": write one, as docs/agents/design-review.md shows.`];
    }
    return marks.flatMap((mark: Readonly<Record<string, unknown>> | null, at) =>
      Object.entries(parts)
        .filter(([part, kind]) => (kind === "list" ? !Array.isArray(mark?.[part]) : typeof mark?.[part] !== "string"))
        .map(([part, kind]) => `Mark ${at + 1} of "${list}" has no "${part}", its ${kind}: write it.`),
    );
  });
}

// Every reason `marks` can't be drawn, each saying what to change.
function refusals(
  { keylines, groups, wrong }: Marks,
  measured: Measured,
  rules: ReadonlyMap<string, string>,
): string[] {
  const badlySaid = (says: string) => [
    ...(says.trim() === "" ? ["A mark's says is empty: say in plain words what it shows."] : []),
    ...(/pixel|px\b|\d[\s-]*(pt|points?)\b/i.test(says)
      ? [`"${says}" says how far in pixels: say it in plain words, such as "a little".`]
      : []),
  ];
  const unmeasured = (things: readonly string[], says: string) =>
    things.filter((id) => measured[id] === undefined).map((id) => `"${says}" names ${id}, which wasn't measured.`);
  return [
    ...(keylines.length === 0
      ? ["There are no keylines: a marked picture shows the lines the Screen is judged by."]
      : []),
    ...(keylines.length > COLOURS.length
      ? [
          `There are ${keylines.length} keylines and at most ${COLOURS.length} are drawn: keep those most things stand on.`,
        ]
      : []),
    ...keylines.flatMap(({ edges, says }) => [
      ...badlySaid(says),
      ...(edges.length === 0 ? [`"${says}" stands on no measured edge: name the edges it stands on.`] : []),
      ...(edges.length > 0 && edges.every((edge) => showsNoShape(edgeOf(edge, measured)?.thing))
        ? [
            `"${says}" stands only on controls with no shape of their own: name an edge that shows, such as their words'.`,
          ]
        : []),
      ...edges.flatMap((edge) => {
        const found = edgeOf(edge, measured);
        if (found === null || !upright(found.side)) {
          return [
            `"${says}" names ${edge}, which is no measured edge: write a measured thing's id, then .left or .right.`,
          ];
        }
        const line = standsAt(edges, measured).find(({ side }) => side === found.side);
        const off = found.thing[found.side] - (line?.at ?? 0);
        return Math.abs(off) > ON_THE_LINE
          ? [
              `"${says}": ${edge} (${found.thing.named}) stands ${off < 0 ? "left" : "right"} of ${line?.from}.${found.side}, so one line can't stand on both.`,
            ]
          : [];
      }),
    ]),
    ...(groups.length > SHADES.length
      ? [`There are ${groups.length} kinds of group and at most ${SHADES.length} are shaded: keep the plainest.`]
      : []),
    ...groups.flatMap(({ each, says }) => [
      ...badlySaid(says),
      ...(each.length === 0 ? [`"${says}" shades nothing: list the things in each group.`] : []),
      ...each.flatMap((things) => {
        const unknown = unmeasured(things, says);
        if (things.length === 0 || unknown.length > 0) {
          return things.length === 0 ? [`"${says}" has a group with nothing in it.`] : unknown;
        }
        const its = things.map((id) => measured[id] as Thing);
        const shade = around(its);
        // What lies across a thing of the group floats over it, as a button left there does.
        const floating = Object.values(measured).filter((thing) =>
          its.some((held) => !apart(thing, held) && !inside(thing, held) && !inside(held, thing)),
        );
        // What is inside a thing of the group is in the group, and what holds the whole group is only behind it.
        const strays = Object.entries(measured).filter(
          ([, thing]) =>
            !apart(thing, shade) && !inside(shade, thing) && ![...its, ...floating].some((held) => inside(thing, held)),
        );
        return strays
          .filter(([id, thing]) => !strays.some(([other, holds]) => other !== id && inside(thing, holds)))
          .map(
            ([id, { named }]) =>
              `"${says}": the shade round ${things.join(", ")} also covers ${id} (${named}): add it, or make the group smaller.`,
          );
      }),
    ]),
    ...wrong.flatMap(({ things = [], between, rule, says }) => [
      ...badlySaid(says),
      ...(rules.has(rule) ? [] : [`"${says}" names the rule "${rule}", which isn't a title in ${STANDARDS}.`]),
      ...(things.length === 0 && between === undefined
        ? [`"${says}" marks nothing: name the things that look wrong, or the edges the space is between.`]
        : []),
      ...unmeasured(things, says),
      ...(between !== undefined && spaceBetween(...between, measured) === null
        ? [
            `"${says}": there is no space between ${between.join(" and ")}: name two measured edges that face each other, such as one's .bottom and the next one's .top.`,
          ]
        : []),
    ]),
  ];
}

const escaped = (words: string) => words.replace(/[&<>"]/g, (letter) => `&#${letter.charCodeAt(0)};`);
const placed = (box: Partial<Box>, look: string, words = "") =>
  `<div style="position:absolute;${Object.entries({ left: box.x, top: box.y, width: box.width, height: box.height })
    .filter(([, size]) => size !== undefined)
    .map(([edge, size]) => `${edge}:${size}px;`)
    .join("")}${look}">${words}</div>`;
const imageOf = (picture: Uint8Array, look: string) =>
  `<img src="data:image/png;base64,${Buffer.from(picture).toString("base64")}" decoding="sync" style="display:block;${look}">`;

// The whole phone, as a page to picture: its screen in `colour`, the page's own, with the page `shown` where it sits.
function phonePage(shown: Uint8Array, colour: string): string {
  const { width, height } = STATE.phone;
  const { top } = pageOnScreen(STATE);
  const hardware = coveringIn(STATE).hardware.map((part) =>
    placed({ ...part, y: part.y + top }, "background:#000;border-radius:99px;"),
  );
  const page = imageOf(shown, `position:absolute;top:${top}px;width:${width}px`);
  return `<div style="position:relative;width:${width}px;height:${height}px;background:${colour}">${page}${hardware.join("")}</div>`;
}

// Room around the phone, over it for the letters, and round a box that marks what looks wrong, all in CSS pixels; guessed.
const AROUND = 28;
const LETTERS = 60;
const LETTER = 16;
// How near each other two letters in one row still read apart, as a share of a letter's size; guessed.
const LETTERS_APART = 2 / 3;
const BOX_ROOM = 6;

// The marked picture, as a page to picture: the Screen's name, the phone with its marks over it, and what each says,
// what looks wrong as its `findings`.
function markedPage(
  screen: string,
  picture: Uint8Array,
  { keylines, groups, wrong }: Marks,
  measured: Measured,
  findings: readonly string[],
): string {
  const { width, height } = STATE.phone;
  const lines = keylines
    .flatMap(({ edges }, line) =>
      standsAt(edges, measured).map(({ at }) => ({
        at,
        letter: String.fromCharCode(65 + line),
        colour: COLOURS[line],
      })),
    )
    .sort((one, other) => one.at - other.at);
  // A letter goes in the lowest row where it is clear of the one before it, so all are read.
  const lastIn: number[] = [];
  const drawnLines = lines.map(({ at, letter, colour }) => {
    const free = lastIn.findIndex((last) => at - last > LETTER * LETTERS_APART);
    const row = free === -1 ? lastIn.length : free;
    lastIn[row] = at;
    const up = row * LETTER;
    return (
      placed({ x: at - 0.75, y: -up, width: 1.5, height: height + up }, `background:${colour};`) +
      placed(
        { x: at - LETTER / 2, y: -up - 1.4 * LETTER, width: LETTER },
        `text-align:center;font-weight:700;color:${colour};`,
        letter,
      )
    );
  });
  // Numbered only where there are several, to tell which words are about which box.
  const called = (at: number) => (wrong.length > 1 ? `${at + 1}` : "");
  const over = ({ left, top, right, bottom }: Sides, room: number, look: string, words?: string) =>
    placed(
      { x: left - room, y: top - room, width: right - left + 2 * room, height: bottom - top + 2 * room },
      look,
      words,
    );
  const shades = groups.flatMap(({ each }, kind) =>
    each.map((things) =>
      over(around(things.map((id) => measured[id] as Thing)), 0, `background:${SHADES[kind]};border-radius:4px;`),
    ),
  );
  const boxes = wrong.flatMap(({ things = [], between }, at) => {
    const number =
      called(at) &&
      `<b style="position:absolute;right:-8px;top:-12px;padding:0 5px;border-radius:9px;background:${ORANGE};color:#fff;font-size:12px">${called(at)}</b>`;
    const look = `box-sizing:border-box;border:3px solid ${ORANGE};border-radius:8px;`;
    const space = between === undefined ? null : spaceBetween(...between, measured);
    return [
      ...things.map((id) => over(measured[id] as Thing, BOX_ROOM, look, number)),
      // A space is washed too, as there is nothing in it to see.
      ...(space === null
        ? []
        : [over(space, 0, `box-sizing:border-box;outline:2px solid ${ORANGE};background:${ORANGE_WASH};`, number)]),
    ];
  });
  const shaded = (kind: number) =>
    `<span style="display:inline-block;width:22px;height:14px;margin-right:6px;vertical-align:-2px;outline:1px solid #ccc;background:${SHADES[kind]}"></span>`;
  const said = [
    ...keylines.map(({ says }, line) => ({
      colour: COLOURS[line],
      says: escaped(`${String.fromCharCode(65 + line)} ${says}`),
    })),
    ...groups.map(({ says }, kind) => ({ colour: "#111", says: shaded(kind) + escaped(says) })),
    ...findings.map((finding, at) => ({
      colour: ORANGE_WORDS,
      says: escaped(`${`Orange ${called(at)}`.trim()}, ${finding}`),
    })),
    ...(findings.length === 0 ? [{ colour: "#111", says: "Follows the standards." }] : []),
  ].map(({ colour, says }) => `<div style="color:${colour}">${says}</div>`);
  return `<div style="padding:${AROUND}px;font:15px -apple-system,sans-serif;color:#111;background:#fff">
    <div style="font-size:22px;font-weight:700;margin-bottom:${LETTERS}px">${escaped(screen)}</div>
    <div style="position:relative;width:${width}px;height:${height}px;outline:1px solid #ccc">${imageOf(picture, `width:${width}px`)}${shades.join("")}${drawnLines.join("")}${boxes.join("")}</div>
    <div style="margin-top:14px;line-height:1.6;font-weight:600">${said.join("")}</div>
  </div>`;
}

// `html` pictured whole on a page `size` or taller.
async function pictured(html: string, size: { readonly width: number; readonly height: number }): Promise<Uint8Array> {
  const page = await (await browserOpened()).newPage({
    viewport: { width: size.width, height: size.height },
    deviceScaleFactor: STATE.pixels,
  });
  try {
    await page.setContent(`<!doctype html><body style="margin:0">${html}`);
    // WebKit may otherwise be pictured before it has decoded an image, leaving it out.
    await page.evaluate(() => Promise.all([...document.images].map((image) => image.decode())));
    return await page.screenshot({ fullPage: true });
  } finally {
    await page.close();
  }
}
