// Tells what words typing into a Bubble move from what anything else moves: a Bubble starts a line tall and grows as its
// words type in, and the feed with it, which is how the page reads, not motion that could jar.

import type { Frame } from "./filming";
import type { Edges } from "./phone";

type Item = NonNullable<Frame["feed"]>["items"][number];
// The least and the most typing moves one edge by, in CSS pixels.
type Reach = readonly [number, number];
type Pushed = readonly [Reach, Reach, Reach, Reach];

const STILL: Reach = [0, 0];
const exactly = (px: number): Reach => [px, px];
const upTo = (from: number, by: number): Reach => [Math.min(from, from + by), Math.max(from, from + by)];

/** `frames`, one after another, each box where it would be had no words typed into a Bubble since it was first drawn;
 * whatever else moves it still does. */
export function typingUndone(frames: readonly Frame[]): Frame[] {
  const undone = new Map<number, Edges>();
  return frames.map((frame, at) => {
    const before = frames[at - 1];
    const pushed = before === undefined ? null : pushedByTyping(before, frame);
    const was = new Map(before?.shown.map((each) => [each.id, each.box]));
    const shown = frame.shown.map((each) => {
      const from = was.get(each.id);
      const by = from === undefined ? null : (pushed?.(each) ?? null);
      if (from !== undefined && by !== null) {
        const so = undone.get(each.id) ?? [0, 0, 0, 0];
        const more = (edge: 0 | 1 | 2 | 3) =>
          so[edge] + Math.min(Math.max(each.box[edge] - from[edge], by[edge][0]), by[edge][1]);
        undone.set(each.id, [more(0), more(1), more(2), more(3)]);
      }
      const off = undone.get(each.id);
      const [left, top, right, bottom] = each.box;
      return off === undefined
        ? each
        : { ...each, box: [left - off[0], top - off[1], right - off[2], bottom - off[3]] as const };
    });
    return { ...frame, shown };
  });
}

// How far typing moves each edge of anything shown from `before` to `now`; null for no words typed between them.
function pushedByTyping(before: Frame, now: Frame): ((each: Frame["shown"][number]) => Pushed | null) | null {
  const { feed } = now;
  if (feed === null || before.feed?.id !== feed.id) {
    return null;
  }
  const were = new Map(before.feed.items.map((item) => [item.id, item]));
  const arrived = feed.items.some((item) => item.bubble !== null && !were.has(item.id));
  // The calm line goes as the first Bubble comes in its place.
  const left = arrived
    ? before.feed.items.filter((item) => item.calm && !feed.items.some(({ id }) => id === item.id))
    : [];
  let above = -left.reduce((sum, item) => sum + item.above + item.high, 0);
  const placed = new Map<number, { readonly above: number; readonly grew: number; readonly was: Item | undefined }>();
  for (const item of feed.items) {
    const was = were.get(item.id);
    const grew = grownByTyping(was, item);
    placed.set(item.id, { above, grew, was });
    above += grew;
  }
  const inAll = above;
  const holders = now.shown.find(({ id }) => id === feed.id)?.within ?? [];
  return ({ id, within, box }) => {
    if (id === feed.id) {
      return [STILL, STILL, STILL, exactly(inAll)];
    }
    // What holds the feed grows with it only once the feed fills it.
    if (holders.includes(id)) {
      return [STILL, STILL, STILL, upTo(0, inAll)];
    }
    const item = feed.items.find((each) => each.id === id || within.includes(each.id));
    const place = item === undefined ? undefined : placed.get(item.id);
    if (item === undefined || place === undefined) {
      return null;
    }
    if (id === item.id) {
      return [STILL, exactly(place.above), STILL, exactly(place.above + place.grew)];
    }
    const down = upTo(place.above, place.grew);
    const { bubble } = item;
    if (bubble === null || !typedInto(place.was, item) || (id !== bubble.id && !within.includes(bubble.id))) {
      return [STILL, down, STILL, down];
    }
    // Its words wrap anywhere within the Bubble, the first of them always starting where they did; anything else in it only
    // widens as it does.
    const wraps = bubble.inLine.some((run) => run === id || within.includes(run));
    if (wraps && box[0] >= bubble.box[0] && box[2] <= bubble.box[2]) {
      const anywhere: Reach = [Number.NEGATIVE_INFINITY, Number.POSITIVE_INFINITY];
      return [id === bubble.inLine[0] ? STILL : anywhere, down, anywhere, down];
    }
    const wasWide = place.was?.bubble?.box ?? bubble.box;
    const wider = bubble.box[2] - bubble.box[0] - (wasWide[2] - wasWide[0]);
    return [STILL, down, upTo(0, wider), down];
  };
}

// Whether `item`'s Bubble holds the words it had as `was`, and more after them.
const typedInto = (was: Item | undefined, { bubble }: Item) =>
  bubble !== null &&
  was !== undefined &&
  was.bubble !== null &&
  bubble.words.length > was.bubble.words.length &&
  bubble.words.startsWith(was.bubble.words);

// How much taller typing makes the feed at `item`, there before as `was`: by a new Bubble as it comes, its
// words no more than a line, and by the lines one typed into gained.
const grownByTyping = (was: Item | undefined, item: Item) => {
  if (was === undefined) {
    const { bubble } = item;
    return bubble === null ? 0 : item.above + item.high - Math.max(0, bubble.lines - bubble.line);
  }
  const gained = typedInto(was, item) ? (item.bubble?.lines ?? 0) - (was.bubble?.lines ?? 0) : 0;
  return Math.min(Math.max(item.high - was.high, 0), Math.max(gained, 0));
};
