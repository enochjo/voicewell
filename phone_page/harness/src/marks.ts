// The marks a design reviewer writes for a Screen. They name measured things, never places, so a mark can't stand where
// nothing does, and what looks wrong names a written rule. A mark that breaks either is refused, saying what to change.

import { readFile } from "node:fs/promises";
import { type Judging, MOST } from "./marked_picture";
import { type Measured, showsNoShape, type Thing } from "./measurements";
import type { Sides } from "./reading";

const STANDARDS = "DESIGN_STANDARDS.md";
// How far apart, in CSS pixels, two edges may be and still stand on one line, as rounding may leave them; guessed.
const ON_THE_LINE = 0.5;

// What a reviewer writes. docs/agents/design-review.md says what each part means. An edge is a thing's id and side, such
// as "words-3.left".
interface Marks {
  readonly keylines: readonly Keyline[];
  readonly groups: readonly Groups[];
  readonly wrong: readonly Wrong[];
}
interface Keyline {
  readonly edges: readonly string[];
  readonly says: string;
}
interface Groups {
  readonly each: readonly (readonly string[])[];
  readonly says: string;
}
interface Wrong {
  readonly things?: readonly string[];
  readonly between?: readonly [string, string];
  readonly rule: string;
  readonly says: string;
}
// What each mark always has, and which of it is a list.
const PARTS = {
  keylines: { edges: "list", says: "words" },
  groups: { each: "list", says: "words" },
  wrong: { rule: "words", says: "words" },
} as const satisfies Record<keyof Marks, Readonly<Record<string, "list" | "words">>>;

// What the marks `written` judge of the Screen `measured`, or every reason one is refused.
export async function judgingOf(
  written: unknown,
  measured: Measured,
): Promise<{ readonly judging: Judging } | { readonly refused: readonly string[] }> {
  const misshapen = shapeRefusals(written);
  if (misshapen.length > 0) {
    return { refused: misshapen };
  }
  const { keylines, groups, wrong } = written as Marks;
  const rules = await ruleTitles();
  const refused = [
    ...(keylines.length === 0
      ? ["There are no keylines: a marked picture shows the lines the Screen is judged by."]
      : []),
    ...(keylines.length > MOST.keylines
      ? [
          `There are ${keylines.length} keylines and at most ${MOST.keylines} are drawn: keep those most things stand on.`,
        ]
      : []),
    ...keylines.flatMap((keyline) => keylineRefusals(keyline, measured)),
    ...(groups.length > MOST.groups
      ? [`There are ${groups.length} kinds of group and at most ${MOST.groups} are shaded: keep the plainest.`]
      : []),
    ...groups.flatMap((kind) => groupRefusals(kind, measured)),
    ...wrong.flatMap((mark) => wrongRefusals(mark, measured, rules)),
  ];
  if (refused.length > 0) {
    return { refused };
  }
  return {
    judging: {
      keylines: keylines.map(({ edges, says }) => ({ at: standsAt(edges, measured).map(({ at }) => at), says })),
      groups: groups.map(({ each, says }) => ({ shades: each.map((ids) => around(thingsNamed(ids, measured))), says })),
      wrong: wrong.map(({ things = [], between, rule, says }) => ({
        things: thingsNamed(things, measured),
        space: between === undefined ? null : spaceBetween(...between, measured),
        says: `${rules.get(rule)}: ${says}`,
      })),
    },
  };
}

// The title of each rule in the standards, and how it is shown, with its star if it has one.
async function ruleTitles(): Promise<ReadonlyMap<string, string>> {
  const titles = (await readFile(STANDARDS, "utf8")).matchAll(/^(★ )?\*\*(.+?)\.?\*\*/gm);
  return new Map([...titles].map(([, star = "", title = ""]) => [title, star + title]));
}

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

const badlySaid = (says: string) => [
  ...(says.trim() === "" ? ["A mark's says is empty: say in plain words what it shows."] : []),
  ...(/pixel|px\b|\d[\s-]*(pt|points?)\b/i.test(says)
    ? [`"${says}" says how far in pixels: say it in plain words, such as "a little".`]
    : []),
];
const unmeasured = (ids: readonly string[], says: string, measured: Measured) =>
  ids.filter((id) => measured[id] === undefined).map((id) => `"${says}" names ${id}, which wasn't measured.`);

function keylineRefusals({ edges, says }: Keyline, measured: Measured): string[] {
  const found = edges.map((named) => ({ named, edge: edgeOf(named, measured) }));
  const noneShows = found.every(({ edge }) => edge !== null && showsNoShape(edge.id, edge.thing));
  return [
    ...badlySaid(says),
    ...(edges.length === 0 ? [`"${says}" stands on no measured edge: name the edges it stands on.`] : []),
    ...(edges.length > 0 && noneShows
      ? [`"${says}" stands only on controls with no shape of their own: name an edge that shows, such as their words'.`]
      : []),
    ...found.flatMap(({ named, edge }) => {
      if (edge === null || !upright(edge.side)) {
        return [
          `"${says}" names ${named}, which is no measured edge: write a measured thing's id, then .left or .right.`,
        ];
      }
      const line = standsAt(edges, measured).find(({ side }) => side === edge.side);
      const off = edge.at - (line?.at ?? 0);
      return Math.abs(off) > ON_THE_LINE
        ? [
            `"${says}": ${named} (${edge.thing.named}) stands ${off < 0 ? "left" : "right"} of ${line?.from}.${edge.side}, so one line can't stand on both.`,
          ]
        : [];
    }),
  ];
}

function groupRefusals({ each, says }: Groups, measured: Measured): string[] {
  return [
    ...badlySaid(says),
    ...(each.length === 0 ? [`"${says}" shades nothing: list the things in each group.`] : []),
    ...each.flatMap((ids) => {
      if (ids.length === 0) {
        return [`"${says}" has a group with nothing in it.`];
      }
      const unknown = unmeasured(ids, says, measured);
      return unknown.length > 0
        ? unknown
        : straysUnder(ids, measured).map(
            ([id, { named }]) =>
              `"${says}": the shade round ${ids.join(", ")} also covers ${id} (${named}): add it, or make the group smaller.`,
          );
    }),
  ];
}

function wrongRefusals(
  { things = [], between, rule, says }: Wrong,
  measured: Measured,
  rules: ReadonlyMap<string, string>,
): string[] {
  return [
    ...badlySaid(says),
    ...(rules.has(rule) ? [] : [`"${says}" names the rule "${rule}", which isn't a title in ${STANDARDS}.`]),
    ...(things.length === 0 && between === undefined
      ? [`"${says}" marks nothing: name the things that look wrong, or the edges the space is between.`]
      : []),
    ...unmeasured(things, says, measured),
    ...(between !== undefined && spaceBetween(...between, measured) === null
      ? [
          `"${says}": there is no space between ${between.join(" and ")}: name two measured edges that face each other, such as one's .bottom and the next one's .top.`,
        ]
      : []),
  ];
}

const thingsNamed = (ids: readonly string[], measured: Measured) =>
  ids.map((id) => measured[id]).filter((thing) => thing !== undefined);

// What the shade round the things `ids` covers that isn't in their group, each by its id; of what holds it, only that.
function straysUnder(ids: readonly string[], measured: Measured): [id: string, thing: Thing][] {
  const group = thingsNamed(ids, measured);
  const shade = around(group);
  // What lies across a thing of the group floats over it, as a button left there does.
  const floating = Object.values(measured).filter((thing) =>
    group.some((held) => !apart(thing, held) && !inside(thing, held) && !inside(held, thing)),
  );
  // What is inside a thing of the group is in the group, and what holds the whole group is only behind it.
  const strays = Object.entries(measured).filter(
    ([, thing]) =>
      !apart(thing, shade) && !inside(shade, thing) && ![...group, ...floating].some((held) => inside(thing, held)),
  );
  return strays.filter(([id, thing]) => !strays.some(([other, holds]) => other !== id && inside(thing, holds)));
}

const SIDES = ["left", "right", "top", "bottom"] as const;
type Side = (typeof SIDES)[number];
const upright = (side: Side) => side === "left" || side === "right";

// The edge `named`, such as "words-3.left", and where it is; null if nothing measured has it.
function edgeOf(named: string, measured: Measured) {
  const [id = "", written] = named.split(".");
  const thing = measured[id];
  const side = SIDES.find((each) => each === written);
  return thing === undefined || side === undefined ? null : { id, thing, side, at: thing[side] };
}

// Where the keyline over `edges` stands: at its first left edge, its first right edge, or both.
const standsAt = (edges: readonly string[], measured: Measured) =>
  (["left", "right"] as const).flatMap((side) => {
    const first = edges.map((edge) => edgeOf(edge, measured)).find((edge) => edge?.side === side);
    return first ? [{ side, at: first.at, from: first.id }] : [];
  });

// The space between two edges, as wide or tall as the narrower of the things they are of; null if there is none, as the
// two don't face each other across it.
function spaceBetween(from: string, to: string, measured: Measured): Sides | null {
  const [one, other] = [edgeOf(from, measured), edgeOf(to, measured)];
  if (one === null || other === null || upright(one.side) !== upright(other.side)) {
    return null;
  }
  const shared = {
    left: Math.max(one.thing.left, other.thing.left),
    right: Math.min(one.thing.right, other.thing.right),
    top: Math.max(one.thing.top, other.thing.top),
    bottom: Math.min(one.thing.bottom, other.thing.bottom),
  };
  const [start, end] = [Math.min(one.at, other.at), Math.max(one.at, other.at)];
  const space = upright(one.side) ? { ...shared, left: start, right: end } : { ...shared, top: start, bottom: end };
  return space.right > space.left && space.bottom > space.top ? space : null;
}

// The least box round all of `things`.
const around = (things: readonly Sides[]): Sides => ({
  left: Math.min(...things.map(({ left }) => left)),
  right: Math.max(...things.map(({ right }) => right)),
  top: Math.min(...things.map(({ top }) => top)),
  bottom: Math.max(...things.map(({ bottom }) => bottom)),
});
const inside = (one: Sides, other: Sides) =>
  one.left >= other.left && one.right <= other.right && one.top >= other.top && one.bottom <= other.bottom;
const apart = (one: Sides, other: Sides) =>
  one.left >= other.right || one.right <= other.left || one.top >= other.bottom || one.bottom <= other.top;
