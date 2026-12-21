// A finger on the page, and filming what each gesture sets moving: each frame stepped and measured, its Motion report,
// its Filmstrip, and where it landed. Touch: a tap is WebKit's own; Playwright's WebKit moves no finger, so a drag is
// made up in the page, with no touches list (ADR 0190).

import type { Page } from "playwright";
import type { Eases, FOR_GOOD, TryPage } from "../../scripted/src/try";
import { darkroomOpened, FILMSTRIP_GAP, sideBySide } from "./darkroom";
import { pictureWritten } from "./drawing_files";
import { MOST_TIME, onLeaving, type Point, STEPS_A_SECOND } from "./phone";

// How many moves a finger dragging makes between where it presses and where it lifts.
const FINGER_MOVES = 10;

export const finger = {
  // Taps the point `at` on the screen.
  tap: (page: Page, at: Point) =>
    gestured(
      page,
      at,
      async () => `tap ${await page.evaluate(namedAt, at)}`,
      () => page.touchscreen.tap(at.x, at.y),
    ),
  // Drags what is at `from` to `to`, on something that takes the drag itself, so nothing scrolls.
  drag: (page: Page, from: Point, to: Point) =>
    gestured(
      page,
      from,
      async () => `drag ${await page.evaluate(namedAt, from)}`,
      () => page.evaluate(fingerMoved, { from, to, moves: FINGER_MOVES, scrolls: false }),
    ),
  // Swipes from `from` to `to`, the page scrolling with the finger as Safari scrolls it, done by script, leaving
  // Safari's own scrolling unchecked.
  swipe: (page: Page, from: Point, to: Point) =>
    gestured(
      page,
      from,
      async () => `swipe ${await page.evaluate(namedAt, from)}`,
      () => page.evaluate(fingerMoved, { from, to, moves: FINGER_MOVES, scrolls: true }),
    ),
};

// Makes the gesture `gesturing` on `page`, filming what it sets moving as `gesture` names it if the page is filmed, from
// where the finger first `touches`.
async function gestured(
  page: Page,
  touches: Point,
  gesture: () => Promise<string>,
  gesturing: () => Promise<void>,
): Promise<void> {
  const filming = filmings.get(page);
  if (filming === undefined) {
    await gesturing();
    return;
  }
  filming.gestures.push(await gesture());
  await filmed(
    page,
    filming,
    async () => {
      await gesturing();
      return true;
    },
    touches,
  );
}

// Run in the page: what a person would call what is drawn at `at`.
function namedAt(at: Point): string {
  const element = document.elementFromPoint(at.x, at.y);
  const control = element?.closest("button, a, input, [role]") ?? element;
  const words = control?.getAttribute("aria-label") ?? (control as HTMLElement | null)?.innerText ?? "the page";
  return words.replace(/\s+/g, " ").trim().slice(0, 40);
}

// Run in the page: a finger pressed at `from`, moved to `to` in `moves` even moves, scrolling the page with it when it
// `scrolls`, and lifted. Its events all go to what it pressed, as a touch's do.
function fingerMoved({ from, to, moves, scrolls }: { from: Point; to: Point; moves: number; scrolls: boolean }) {
  const pressed = document.elementFromPoint(from.x, from.y);
  if (pressed === null) {
    throw new Error("A finger presses something drawn");
  }
  const sent = (phase: "down" | "move" | "up", at: Point) => {
    // WebKit lets the page capture only a pointer it has, and the one a page always has is numbered 1.
    pressed.dispatchEvent(
      new PointerEvent(`pointer${phase}`, {
        pointerId: 1,
        pointerType: "touch",
        isPrimary: true,
        clientX: at.x,
        clientY: at.y,
        bubbles: true,
        cancelable: true,
        composed: true,
      }),
    );
    const touch = document.createEvent("TouchEvent");
    touch.initEvent({ down: "touchstart", move: "touchmove", up: "touchend" }[phase], true, true);
    pressed.dispatchEvent(touch);
  };
  sent("down", from);
  let was = from;
  for (let move = 1; move <= moves; move++) {
    const at = { x: from.x + ((to.x - from.x) * move) / moves, y: from.y + ((to.y - from.y) * move) / moves };
    if (scrolls) {
      window.scrollBy(was.x - at.x, was.y - at.y);
    }
    sent("move", at);
    was = at;
  }
  sent("up", to);
}

// A page whose gestures are filmed: the Scene it was opened on, each gesture made on it so far, and every film made,
// by name.
export interface Filming {
  readonly scene: string;
  readonly gestures: string[];
  readonly films: Map<string, MotionReport>;
}
const filmings = new WeakMap<Page, Filming>();
onLeaving((page) => filmings.delete(page));
// Films each gesture made on `page` from now on into `filming`, or none.
export const filmedFromNow = (page: Page, filming: Filming | null) =>
  filming === null ? filmings.delete(page) : filmings.set(page, filming);
export const isFilmed = (page: Page) => filmings.has(page);

// What a frame moves less than, in CSS pixels, is weighed as standing still when a jump is weighed against it.
const STANDING_STILL = 1;
// The only properties motion may animate, as the compositor moves them without laying the page out again.
const LAYOUT_FREE = ["transform", "opacity"];
// How many frames a Filmstrip shows, evenly spaced, the first and the last among them.
const FILMSTRIP_FRAMES = 9;
// A film's name: the Scene's and each of `gestures` made on it, or its opening if none.
export const filmName = (scene: string, gestures: readonly string[]) =>
  `${scene} -- ${gestures.length === 0 ? "opens" : gestures.join(", then ")}`;

// Films `gesture`, from where it `touched`, or an opening or wait, into `filming`, with a Shot where it lands, unless
// it set nothing off; fails if the same film was made before and moved otherwise.
export async function filmed(
  page: Page,
  filming: Filming,
  gesture: () => Promise<boolean>,
  touched: Point | null,
): Promise<void> {
  const name = filmName(filming.scene, filming.gestures);
  let before: Frame | null = null;
  if (filming.gestures.length > 0) {
    await page.evaluate(gestureBegins);
    before = await frameAfter(page, 0);
  }
  const target = touched === null ? null : await page.evaluate(touchedBox, touched);
  if (!(await gesture())) {
    return;
  }
  const frames = [await frameAfter(page, 0)];
  // Pictured are the frames the Filmstrip will show, as long as what was set moving says it lasts, then every frame
  // past that, and the last.
  const lasts = Math.ceil((await page.evaluate(motionLeft)) * STEPS_A_SECOND) + 2;
  const foreseen = new Set(filmstripFrames(lasts));
  const pictures = new Map([[0, await page.screenshot({ scale: "css" })]]);
  const seen = (frame: number) => foreseen.has(frame) || frame >= lasts;
  for (let last = frames[0]; last?.moving; last = frames.at(-1)) {
    if (frames.length > MOST_TIME * STEPS_A_SECOND) {
      throw new Error(`${name}: the motion ends within the most time a page is stepped for`);
    }
    // Up to the next frame pictured, or the first standing still.
    let next = frames.length;
    while (!seen(next)) {
      next++;
    }
    frames.push(...(await framesAfter(page, 1 / STEPS_A_SECOND, next - frames.length + 1, true)));
    const at = frames.length - 1;
    if (seen(at) || !frames[at]?.moving) {
      pictures.set(at, await page.screenshot({ scale: "css" }));
    }
  }
  // What finishing set off has been drawn too.
  await frameAfter(page, 0);
  const after = await frameAfter(page, 0);
  // Each frame the Filmstrip shows, or the one pictured nearest it.
  const pictured = [...pictures.keys()];
  const nearest = (frame: number) =>
    pictured.reduce((best, each) => (Math.abs(each - frame) < Math.abs(best - frame) ? each : best));
  const shown = [...new Set(filmstripFrames(frames.length).map(nearest))].map((frame) => pictures.get(frame));
  const way = { scene: filming.scene, taps: [...filming.gestures] };
  await pictureWritten(
    { kind: "Filmstrip", name, ...way },
    await filmstripOf(shown.filter((picture) => picture !== undefined)),
  );
  // Where the gesture landed, standing still, is its Shot.
  const landed = pictures.get(Math.max(...pictured));
  if (filming.gestures.length > 0 && landed !== undefined) {
    await pictureWritten({ kind: "Shot", name: `${name} -- landed`, ...way }, landed);
  }
  const loop = after.loop === 0 ? null : await loopFilmed(page, after);
  if (loop !== null) {
    await pictureWritten({ kind: "loop's Filmstrip", name, ...way }, loop.filmstrip);
  }
  const report = {
    ...motionReported(before ?? frames[0] ?? after, frames, after, target),
    loop: loop?.report ?? null,
  };
  const made = filming.films.get(name);
  if (made !== undefined && JSON.stringify(made) !== JSON.stringify(report)) {
    throw new Error(`${name}: filmed twice, it moved otherwise each time`);
  }
  filming.films.set(name, report);
  await pictureWritten({ kind: "Motion report", name, ...way }, `${JSON.stringify(report, null, 2)}\n`);
}

// The report and Filmstrip of one loop of what moves for good on `page`, from `after`; filmed once for the same loop
// of the same animations on the same boxes, as its report, of those alone, is the same on whichever page films it.
async function loopFilmed(
  page: Page,
  after: Frame,
): Promise<{ readonly report: LoopReport; readonly filmstrip: Uint8Array }> {
  const looping = after.shown.filter((each) => each.forGood).map(({ what, box }) => [what, box]);
  const looks = JSON.stringify([after.loop, after.animatedForGood, looping]);
  const known = loopsFilmed.get(looks);
  const steps = Math.round(after.loop * STEPS_A_SECOND);
  if (known !== undefined) {
    // Time still passes, as the page is let stand still, by the same steps, so what the page shows next is the same.
    await page.evaluate(
      async ({ steps, step }) => {
        for (let at = 0; at < steps; at++) {
          await (window as unknown as TryPage).stepped(step, at < steps - 1);
        }
      },
      { steps, step: 1 / STEPS_A_SECOND },
    );
    return await known;
  }
  const filming = (async () => {
    const loop = [after];
    // The first and last steps are among those shown.
    const shown = new Set(filmstripFrames(steps + 1));
    const pictures = [await page.screenshot({ scale: "css" })];
    while (loop.length <= steps) {
      let next = loop.length;
      while (!shown.has(next)) {
        next++;
      }
      loop.push(...(await framesAfter(page, 1 / STEPS_A_SECOND, next - loop.length + 1, false)));
      pictures.push(await page.screenshot({ scale: "css" }));
    }
    const report = loopReported(loop);
    if (report === null) {
      throw new Error("A loop is filmed over at least its first frame");
    }
    return { report, filmstrip: await filmstripOf(pictures) };
  })();
  loopsFilmed.set(looks, filming);
  return await filming;
}
// Each loop filmed, by its length and the animations moving in it.
const loopsFilmed = new Map<string, Promise<{ readonly report: LoopReport; readonly filmstrip: Uint8Array }>>();
// A picture of the screen, as a PNG.
type Picture = Awaited<ReturnType<Page["screenshot"]>>;

// The frames of `frames` a Filmstrip shows, evenly spaced, the first and the last among them.
function filmstripFrames(frames: number): number[] {
  return [
    ...new Set(
      Array.from({ length: FILMSTRIP_FRAMES }, (_, at) => Math.round((at * (frames - 1)) / (FILMSTRIP_FRAMES - 1))),
    ),
  ];
}

// The Filmstrip of `pictures`, a film's frames, drawn in the darkroom.
async function filmstripOf(pictures: readonly Picture[]): Promise<Uint8Array> {
  const room = darkroomOpened();
  const shown = filmstripFrames(pictures.length).flatMap((at) => pictures[at] ?? []);
  const { picture } = await room.drawn(sideBySide, { pictures: shown.map(room.held), gap: FILMSTRIP_GAP });
  return picture;
}

/** @public One film's Motion report: its numbers and what each is of, and those of one loop of what it set moving for
 * good. */
export interface MotionReport {
  // How many frames the motion lasted, from the first, drawn as the gesture ends, to the first standing still.
  readonly frames: number;
  // Each property animated other than by the motion module, by what it animates on.
  readonly outsideTheModule: readonly string[];
  // Each property animated that isn't transform or opacity, by what it animates on.
  readonly notLayoutFree: readonly string[];
  readonly largestJump: Jump;
  readonly startSnap: Measured;
  readonly endSnap: Measured;
  // What showed mid-motion though it showed neither as the motion began nor once it settled.
  readonly flashes: readonly string[];
  // How far past where it ends anything went, what isn't declared springy and what is.
  readonly overshoot: Measured;
  readonly springyOvershoot: Measured;
  readonly loop: LoopReport | null;
}
/** @public One loop of what moves for good: how many frames it lasted, and what it animates, jumps and flashes, as
 * above. */
export interface LoopReport {
  readonly frames: number;
  readonly notLayoutFree: readonly string[];
  readonly largestJump: Jump;
  readonly flashes: readonly string[];
}
/** @public The frame that moved something furthest against the frames on either side of it. */
export interface Jump {
  readonly times: number;
  readonly px: number;
  readonly what: string;
  readonly frame: number;
}
/** @public The most of one measure, in CSS pixels, and what it was of; nothing where nothing moved. */
export interface Measured {
  readonly px: number;
  readonly what: string;
}

// One frame as the page draws it: everything shown, where on screen, whether it is in something moved springily; every
// property animated since the gesture began, by what it animates on, by motion that ends and motion for good, and those
// animated outside the motion module; whether anything that ends is still moving; and how long one loop of what was set
// moving for good since lasts, in seconds, 0 if nothing was.
interface Frame {
  readonly shown: readonly {
    readonly id: number;
    readonly what: string;
    // What holds it, each drawn, from the nearest out.
    readonly within: readonly number[];
    readonly box: Edges;
    readonly springy: boolean;
    // Whether it is in something moved for good.
    readonly forGood: boolean;
  }[];
  readonly animated: readonly string[];
  readonly animatedForGood: readonly string[];
  readonly outside: readonly string[];
  readonly moving: boolean;
  readonly loop: number;
}
// A box's left, top, right and bottom edges, in CSS pixels from the screen's top left.
type Edges = readonly [number, number, number, number];

// Run in the page: how long, in seconds, the longest motion that ends, set off since the gesture began, has left.
function motionLeft(): number {
  const before = (window as unknown as { animatedBefore?: Set<Animation> }).animatedBefore;
  const left = document
    .getAnimations()
    .filter((animation) => !before?.has(animation) && animation.id !== ("endless" satisfies typeof FOR_GOOD))
    .map((animation) => {
      const { endTime, iterations } = animation.effect?.getComputedTiming() ?? {};
      return iterations === Number.POSITIVE_INFINITY
        ? 0
        : (Number(endTime ?? 0) - Number(animation.currentTime ?? 0)) / 1000;
    });
  return Math.max(0, ...left);
}

// Run in the page: the box of what a finger touching `at` touches, the control it is part of, or what is drawn there.
function touchedBox(at: Point): Edges {
  const element = document.elementFromPoint(at.x, at.y);
  const box = (element?.closest("button, a, input, [role]") ?? element)?.getBoundingClientRect();
  return box === undefined ? [at.x, at.y, at.x, at.y] : [box.left, box.top, box.right, box.bottom];
}

// Run in the page as a gesture begins: notes what is animated already, so each frame after gives only what the gesture
// set off.
function gestureBegins(): void {
  Object.assign(window, { animatedBefore: new Set(document.getAnimations()) });
}

// Steps the time of the page on `page` on by `seconds`, if any, waits for it to draw it, and gives the frame drawn.
async function frameAfter(page: Page, seconds: number): Promise<Frame> {
  const [frame] = await framesAfter(page, seconds, 1, false);
  if (frame === undefined) {
    throw new Error("A page stepped once draws a frame");
  }
  return frame;
}

// Steps the time of the page on `page` on by `seconds`, `count` times, or `untilStill` until nothing that ends still
// moves, and gives each frame; it waits for the page to draw only the last, and any between the page would answer.
async function framesAfter(page: Page, seconds: number, count: number, untilStill: boolean): Promise<Frame[]> {
  const frames: Frame[] = [];
  for (const { fresh, changed, gone, ...drawn } of await page.evaluate(framesDrawn, { seconds, count, untilStill })) {
    const shown = new Map(fresh ? [] : framesShown.get(page));
    for (const id of gone) {
      shown.delete(id);
    }
    for (const each of changed) {
      shown.set(each.id, each);
    }
    framesShown.set(page, shown);
    frames.push({ ...drawn, shown: [...shown.values()] });
  }
  return frames;
}
// What each page last showed, by each element's number, as frameAfter last gave it.
const framesShown = new WeakMap<Page, ReadonlyMap<number, Frame["shown"][number]>>();

// Run in the page: as framesAfter, giving of each frame only what changed since the last given on this page, or all,
// `fresh`, if none; each element where it shows, cut to what holds it, keeping one number from frame to frame.
async function framesDrawn({
  seconds,
  count,
  untilStill,
}: {
  seconds: number;
  count: number;
  untilStill: boolean;
}): Promise<
  (Omit<Frame, "shown"> & {
    readonly fresh: boolean;
    readonly changed: Frame["shown"];
    readonly gone: readonly number[];
  })[]
> {
  // The frame as it stands now.
  function frameNow() {
    const numbered = window as unknown as {
      numbers?: WeakMap<Element, number>;
      counted?: number;
      animatedBefore?: Set<Animation>;
      lastShown?: Map<number, string>;
    };
    const fresh = numbered.numbers === undefined;
    numbered.numbers ??= new WeakMap();
    const numbers = numbered.numbers;
    const named = (element: Element) =>
      `${element.tagName.toLowerCase()}${element.classList.length > 0 ? `.${element.classList[0]}` : ""}`;
    const animations = document.getAnimations();
    const springy = animations
      .filter((animation) => animation.id === ("springy" satisfies Eases))
      .map((animation) => (animation.effect as KeyframeEffect).target);
    // What moves for good, set moving since the gesture began: what the motion module names so, and anything else that
    // repeats for good.
    const forGood = (animation: Animation) =>
      animation.id === ("endless" satisfies typeof FOR_GOOD) ||
      animation.effect?.getComputedTiming().iterations === Number.POSITIVE_INFINITY;
    const loopingParts = animations
      .filter((animation) => !numbered.animatedBefore?.has(animation) && forGood(animation))
      .map((animation) => (animation.effect as KeyframeEffect).target);
    // What each element holding others lets them show in, cut by what holds it, as it hides what overflows it; what a
    // fixed element holds is cut by nothing outside it.
    const everywhere = [Number.NEGATIVE_INFINITY, Number.NEGATIVE_INFINITY, Infinity, Infinity] as const;
    const holds = new Map<Element, Edges>();
    const heldIn = (holder: Element | null): Edges => {
      if (holder === null || holder === document.body) {
        return everywhere;
      }
      const known = holds.get(holder);
      if (known !== undefined) {
        return known;
      }
      const style = getComputedStyle(holder);
      const outside = style.position === "fixed" ? everywhere : heldIn(holder.parentElement);
      const at = holder.getBoundingClientRect();
      const cut =
        style.overflowX === "visible" && style.overflowY === "visible"
          ? outside
          : ([
              Math.max(outside[0], at.left),
              Math.max(outside[1], at.top),
              Math.min(outside[2], at.right),
              Math.min(outside[3], at.bottom),
            ] as const);
      holds.set(holder, cut);
      return cut;
    };
    const shown = [];
    for (const element of document.body.querySelectorAll("*")) {
      const whole = element.getBoundingClientRect();
      const cut = getComputedStyle(element).position === "fixed" ? everywhere : heldIn(element.parentElement);
      const left = Math.max(whole.left, cut[0]);
      const top = Math.max(whole.top, cut[1]);
      const at = { left, top, right: Math.min(whole.right, cut[2]), bottom: Math.min(whole.bottom, cut[3]) };
      const drawn = element instanceof HTMLElement || element instanceof SVGSVGElement;
      if (
        !drawn ||
        at.right <= at.left ||
        at.bottom <= at.top ||
        !element.checkVisibility({ opacityProperty: true, visibilityProperty: true })
      ) {
        continue;
      }
      if (!numbers.has(element)) {
        numbered.counted = (numbered.counted ?? 0) + 1;
        numbers.set(element, numbered.counted);
      }
      const within: number[] = [];
      for (let holder = element.parentElement; holder !== null; holder = holder.parentElement) {
        const number = numbers.get(holder);
        if (number !== undefined) {
          within.push(number);
        }
      }
      shown.push({
        id: numbers.get(element) ?? 0,
        what: named(element),
        within,
        box: [at.left, at.top, at.right, at.bottom] as const,
        springy: springy.some((target) => target?.contains(element)),
        forGood: loopingParts.some((target) => target?.contains(element)),
      });
    }
    // Each shown as last given, so only what changed is given again.
    const last = numbered.lastShown ?? new Map<number, string>();
    const now = new Map(shown.map((each) => [each.id, JSON.stringify(each)]));
    numbered.lastShown = now;
    const notAnimated = ["offset", "computedOffset", "easing", "composite"];
    const animatedBy = (some: readonly Animation[]) =>
      some.flatMap((animation) => {
        const effect = animation.effect as KeyframeEffect;
        const on = `${effect.target === null ? "nothing" : named(effect.target)}${effect.pseudoElement ?? ""}`;
        const properties = new Set(effect.getKeyframes().flatMap((keyframe) => Object.keys(keyframe)));
        return [...properties]
          .filter((property) => !notAnimated.includes(property))
          .map((property) => `${property.replace(/[A-Z]/g, (capital) => `-${capital.toLowerCase()}`)} on ${on}`);
      });
    const started = animations.filter((animation) => !numbered.animatedBefore?.has(animation));
    const loops = started.filter(forGood).map((animation) => {
      const { delay = 0, duration } = animation.effect?.getComputedTiming() ?? {};
      return (delay + Number(duration ?? 0)) / 1000;
    });
    return {
      fresh,
      changed: shown.filter((each) => last.get(each.id) !== now.get(each.id)),
      gone: [...last.keys()].filter((id) => !now.has(id)),
      animated: animatedBy(started.filter((animation) => !forGood(animation))),
      animatedForGood: animatedBy(started.filter(forGood)),
      outside: animatedBy(started.filter((animation) => animation.id === "")),
      moving: clock.moving(),
      loop: Math.max(0, ...loops),
    };
  }

  const tried = window as unknown as TryPage;
  const clock = await tried.clock;
  const frames = [];
  for (let at = 0; at < count; at++) {
    const last = at === count - 1;
    await tried.stepped(seconds, !last);
    frames.push(frameNow());
    if (untilStill && !clock.moving()) {
      if (!last) {
        await tried.stepped(0);
      }
      break;
    }
  }
  return frames;
}

// The Motion report of `frames`, the motion a gesture set off, from the page `before` it to the page `after` it
// settled, and of `loop`, one loop of what it set moving for good after; null if it set nothing so.
function motionReported(
  before: Frame,
  frames: readonly Frame[],
  after: Frame,
  target: Edges | null,
): Omit<MotionReport, "loop"> {
  const first = frames[0] ?? after;
  const last = frames.at(-1) ?? after;
  const everyId = idsIn(frames);
  const moving = movingIn(frames);
  // Off from what was there before: itself; or, new, whichever is nearest of the same kind of thing drawn there, what
  // holds it drawn there, filled, and what was touched, grown out of from within; nothing if it isn't shown yet.
  const startSnaps = moving.map((id) => {
    const start = boxIn(first, id);
    const was = boxIn(before, id);
    const what = whatIs(frames, id);
    const holders = shownIn(first).get(id)?.within ?? [];
    const px =
      start === undefined
        ? 0
        : was === undefined
          ? Math.min(
              ...before.shown
                .filter((each) => each.what === what || holders.includes(each.id))
                .map((each) => apart(start, each.box)),
              target === null ? Number.POSITIVE_INFINITY : outside(start, target),
            )
          : apart(start, was);
    return { px: round(px), what };
  });
  // Off from what is there after: itself, or, gone, whatever it shrinks into; nothing if it no longer shows.
  const endSnaps = moving.map((id) => {
    const end = boxIn(last, id);
    const settled = boxIn(after, id);
    const px = end === undefined ? 0 : settled === undefined ? nearest(end, after) : apart(end, settled);
    return { px: round(px), what: whatIs(frames, id) };
  });
  // Past its end, edge by edge, in the way that edge travels.
  const overshoots = moving.map((id) => {
    const boxes = frames.flatMap((frame) => shownIn(frame).get(id) ?? []);
    const start = boxes[0]?.box ?? [0, 0, 0, 0];
    const end = boxIn(after, id) ?? boxes.at(-1)?.box ?? start;
    const past = Math.max(
      0,
      ...boxes.flatMap(({ box }) =>
        box.map((edge, at) => (edge - (end[at] ?? 0)) * Math.sign((end[at] ?? 0) - (start[at] ?? 0))),
      ),
    );
    return { px: round(past), what: whatIs(frames, id), springy: boxes.some((each) => each.springy) };
  });
  return {
    frames: frames.length,
    outsideTheModule: [...new Set([...frames, after].flatMap((frame) => frame.outside))].sort(),
    notLayoutFree: notLayoutFree(frames.flatMap((frame) => frame.animated)),
    largestJump: largestJump(frames),
    startSnap: most(startSnaps),
    endSnap: most(endSnaps),
    flashes: [
      ...new Set(
        everyId
          .filter((id) => boxIn(first, id) === undefined && boxIn(after, id) === undefined)
          .map((id) => whatIs(frames, id)),
      ),
    ].sort(),
    overshoot: most(overshoots.filter((each) => !each.springy).map(({ px, what }) => ({ px, what }))),
    springyOvershoot: most(overshoots.filter((each) => each.springy).map(({ px, what }) => ({ px, what }))),
  };
}

// The report of one loop of what moves for good, of `whole`, its frames, the first and last the page as it began and
// ended, measuring only what is moved for good in any of them; null for no loop.
function loopReported(whole: readonly Frame[]): LoopReport | null {
  const looping = new Set(whole.flatMap((frame) => frame.shown.filter((each) => each.forGood).map(({ id }) => id)));
  const loop = whole.map((frame) => ({ ...frame, shown: frame.shown.filter(({ id }) => looping.has(id)) }));
  const first = loop[0];
  const last = loop.at(-1);
  if (first === undefined || last === undefined) {
    return null;
  }
  return {
    frames: loop.length,
    notLayoutFree: notLayoutFree(loop.flatMap((frame) => frame.animatedForGood)),
    largestJump: largestJump(loop),
    flashes: [
      ...new Set(
        idsIn(loop)
          .filter((id) => boxIn(first, id) === undefined && boxIn(last, id) === undefined)
          .map((id) => whatIs(loop, id)),
      ),
    ].sort(),
  };
}

// How far apart two boxes are, by the edge furthest apart.
const apart = (one: Edges, other: Edges) => Math.max(...one.map((edge, at) => Math.abs(edge - (other[at] ?? 0))));
const round = (px: number) => Math.round(px * 100) / 100;
// What `frame` shows, by each element's number, found once for each frame.
const byNumber = new WeakMap<Frame, ReadonlyMap<number, Frame["shown"][number]>>();
const shownIn = (frame: Frame) => {
  const known = byNumber.get(frame) ?? new Map(frame.shown.map((each) => [each.id, each]));
  byNumber.set(frame, known);
  return known;
};
const boxIn = (frame: Frame | undefined, id: number) => (frame === undefined ? undefined : shownIn(frame).get(id)?.box);
// How far `box` is from the nearest box drawn in `frame`.
const nearest = (box: Edges, frame: Frame) => Math.min(...frame.shown.map((each) => apart(box, each.box)));
// How far `box` reaches out of `holder`, by the edge furthest out; 0 inside it.
const outside = (box: Edges, holder: Edges) =>
  Math.max(0, holder[0] - box[0], holder[1] - box[1], box[2] - holder[2], box[3] - holder[3]);
const most = (measured: readonly Measured[]) =>
  measured.reduce((top, each) => (each.px > top.px ? each : top), { px: 0, what: "nothing" });
const idsIn = (frames: readonly Frame[]) => [...new Set(frames.flatMap((frame) => frame.shown.map((each) => each.id)))];
const whatIs = (frames: readonly Frame[], id: number) => {
  for (const frame of frames) {
    const shown = shownIn(frame).get(id);
    if (shown !== undefined) {
      return shown.what;
    }
  }
  return "";
};

// Each element whose box changes from one of `frames` to the next.
function movingIn(frames: readonly Frame[]): number[] {
  return idsIn(frames).filter((id) =>
    frames.some((frame, at) => {
      const was = boxIn(frames[at - 1], id);
      const now = boxIn(frame, id);
      return was !== undefined && now !== undefined && apart(was, now) > 0;
    }),
  );
}

// The frame of `frames` that moves something furthest against the frames on either side of it.
function largestJump(frames: readonly Frame[]): Jump {
  const jumps = movingIn(frames).flatMap((id) => {
    const steps = frames.map((frame, at) => {
      const was = boxIn(frames[at - 1], id);
      const now = boxIn(frame, id);
      return was === undefined || now === undefined ? 0 : apart(was, now);
    });
    return steps.map((px, frame) => ({
      times: round(px / Math.max(steps[frame - 1] ?? 0, steps[frame + 1] ?? 0, STANDING_STILL)),
      px: round(px),
      what: whatIs(frames, id),
      frame,
    }));
  });
  return jumps.reduce((top, each) => (each.times > top.times ? each : top), {
    times: 0,
    px: 0,
    what: "nothing",
    frame: 0,
  });
}

// Each of `animated` that isn't a layout-free property.
function notLayoutFree(animated: readonly string[]): string[] {
  return [...new Set(animated)]
    .filter((each) => !LAYOUT_FREE.some((property) => each.startsWith(`${property} on `)))
    .sort();
}
