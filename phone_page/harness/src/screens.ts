// One Screen's test, the same for every Screen: opened directly, drawn in each Stress state, each control tapped once
// from a fresh opening and what follows filmed, waited on for the World, its glide caught, its menu's button dragged and
// its pop-up closed; and where each tap or wait lands on the list of Screens.

import type { Page } from "playwright";
import type { Place } from "../../page/src/pure_piece";
import type { TryPage } from "../../scripted/src/try";
import { drawnIn, type Glide, glideCaught, type View } from "./drawing";
import { type Redrawn, redrawnOf, timed } from "./drawing_files";
import { filmed, filmName, finger, gestureBegun, type MotionReport } from "./filming";
import { controlAt, draggedBox, keyOf, type Look, looked, pointOn } from "./looking";
import { afresh, directly, type Opens } from "./opening";
import {
  type Box,
  eachInItsState,
  FILMED,
  onPage,
  type Point,
  STEPS_A_SECOND,
  type State,
  settled,
  steppedUntil,
} from "./phone";

// The longest, in seconds of the page's time, a Screen's opening is waited on for the World to set something moving;
// longer than any Scene's World takes to answer.
export const LONGEST_WAIT = 5;

/** @public What the page shows standing somewhere: its place, as the pure piece says, and each run of words drawn. */
export interface Shown {
  readonly place: Place["kind"];
  readonly words: readonly string[];
}
const shownBy = ({ showing, words }: Look): Shown => ({ place: showing.place, words });

/** @public Where one tap, or waiting for the World, led from a Screen: its `gesture`, its film's name, every Screen on the
 * list it may have landed on, none where the list lacks it, what tells where it landed from every Screen, and what shows. */
export interface Landing {
  readonly gesture: string;
  readonly film: string;
  readonly on: readonly string[];
  readonly told: string;
  readonly shown: Shown;
}

/** @public One Screen, tested: every way the page failed, naming the Screen and what was done; what it shows as opened;
 * where each tap and wait landed; each film's Motion report, by name; each view drawn; each glide caught; where its menu's
 * button docks, dragged to the top left, and how far docking there or back moved the page, in CSS pixels; what
 * its pop-up closed back into; and each file drawn twice. */
export interface ScreenTested {
  readonly name: string;
  readonly broke: readonly string[];
  readonly shown: Shown;
  readonly landings: readonly Landing[];
  readonly films: ReadonlyMap<string, MotionReport>;
  readonly views: readonly View[];
  readonly glides: readonly Glide[];
  readonly docked: Box | null;
  readonly movedByDocking: number;
  readonly closedInto: string | null;
  readonly redrawn: readonly Redrawn[];
}

// Tests each of `names`, of the Screens `listed`, drawing it in each of `states`, those `twice` over again on pages
// loaded for them, and gives each in turn once it is finished, the rest going on meanwhile. One failing leaves them tested.
export async function* screensTested(
  names: readonly string[],
  states: readonly State[],
  twice: readonly string[],
  listed: ReadonlyMap<string, Look>,
): AsyncGenerator<ScreenTested> {
  const jobs = names.flatMap((name) => {
    const look = listed.get(name);
    if (look === undefined) {
      throw new Error(`${name} is on the list of Screens`);
    }
    const testing = { name, look, listed };
    return [
      ...jobsOf(testing, states, directly),
      ...(twice.includes(name) ? jobsOf(testing, states, afresh) : []),
      ...jobsOnce(testing, states),
    ].map((job) => ({ ...job, name, found: Promise.withResolvers<Found>() }));
  });
  const working = timed("testing the Screens", () =>
    eachInItsState(jobs, async ({ work, found }) =>
      found.resolve(await work().catch((failed: Error): Found => ({ broke: failed.message }))),
    ),
  );
  for (const name of names) {
    const finding = Promise.all(jobs.filter((job) => job.name === name).map(({ found }) => found.promise));
    // The work failing as a whole, as when the browser goes, fails whichever is waited for.
    const its = await Promise.race([finding, working.then(() => finding)]);
    yield {
      name,
      broke: [...new Set(its.flatMap(({ broke }) => broke ?? []))],
      shown: shownBy(listed.get(name) as Look),
      landings: [...new Map(its.flatMap(({ landing }) => (landing ? [[landing.film, landing]] : []))).values()],
      films: new Map(its.flatMap(({ film }) => (film === undefined ? [] : [film]))),
      views: [...new Map(its.flatMap(({ views }) => views ?? []).map((view) => [view.shot, view])).values()],
      glides: its.flatMap(({ glide }) => glide ?? []),
      docked: its.find(({ docked }) => docked !== undefined)?.docked ?? null,
      movedByDocking: Math.max(0, ...its.map(({ movedByDocking }) => movedByDocking ?? 0)),
      closedInto: its.find(({ closedInto }) => closedInto !== undefined)?.closedInto ?? null,
      redrawn: redrawnOf(name),
    };
  }
}

// A Screen being tested: its look once opened, and every Screen's on the list.
interface Testing {
  readonly name: string;
  readonly look: Look;
  readonly listed: ReadonlyMap<string, Look>;
}
// One part of a Screen's test, done on a page held in `state`, and what it finds.
interface Job {
  readonly state: State;
  readonly work: () => Promise<Found>;
}
interface Found {
  readonly broke?: string;
  readonly landing?: Landing;
  readonly film?: readonly [string, MotionReport];
  readonly views?: readonly View[];
  readonly glide?: Glide;
  readonly docked?: Box;
  readonly movedByDocking?: number;
  readonly closedInto?: string | null;
}

// The parts of a Screen's test that draw it: each gesture filmed, and each Stress state.
function jobsOf(testing: Testing, states: readonly State[], opens: Opens): Job[] {
  const { name, look } = testing;
  return [
    ...gesturesOn(look).map((gesture) => ({ state: FILMED, work: () => gestureFilmed(testing, gesture, opens) })),
    ...states
      .filter((state) => isDrawnIn(state, look))
      .map((state) => ({ state, work: async () => ({ views: await drawnIn(name, state, opens) }) })),
  ];
}

// Whether a Screen that looks as `look` is drawn in `state`: with the keyboard up only where there is a text field.
export const isDrawnIn = ({ keyboard }: State, { fields }: Look) => !keyboard || fields.length > 0;

// One thing done to a Screen that may set it moving: opening it; tapping the control in place `at` among those it shows;
// or waiting on it for the World.
export type Gesture =
  | { readonly kind: "open"; readonly named: null }
  | { readonly kind: "tap"; readonly named: string; readonly at: number }
  | { readonly kind: "wait"; readonly named: "waits" };

// Everything done to a Screen that looks as `look`: opened, each control tapped, and waited on.
export const gesturesOn = (look: Look): readonly Gesture[] => [
  { kind: "open", named: null },
  ...look.controls.map(({ at, name }, place) => {
    const alike = look.controls.slice(0, place).filter((each) => each.name === name).length;
    return { kind: "tap", named: `tap ${name}${alike === 0 ? "" : `, number ${alike + 1}`}`, at } as const;
  }),
  { kind: "wait", named: "waits" },
];

// Readies `page` for `gesture` on `screen`, opened by `opens` and, unless opening is the gesture, standing still, noted
// among the page's `gestures`: where it touches, if anywhere, and what makes it, giving whether it set anything off.
export async function gestureReadied(
  page: Page,
  screen: string,
  gesture: Gesture,
  opens: Opens,
  gestures: string[],
): Promise<{ readonly touches: Point | null; readonly make: () => Promise<boolean> }> {
  const done = (doing: Promise<void>) => doing.then(() => true);
  if (gesture.kind === "open") {
    return { touches: null, make: () => done(opens(page, screen)) };
  }
  await opens(page, screen);
  await settled(page);
  gestures.push(gesture.named);
  const touches = gesture.kind === "tap" ? await pointOn(page, gesture.at) : null;
  if (gesture.kind === "tap" && touches === null) {
    throw new Error("the control is no longer shown to tap");
  }
  await gestureBegun(page);
  return {
    touches,
    make: () =>
      touches === null
        ? steppedUntil(page, "moving", LONGEST_WAIT, 1 / STEPS_A_SECOND)
        : done(finger.tap(page, touches)),
  };
}

// The parts that draw nothing: a glide caught, unless a pop-up lies over it; the menu's button dragged; and the pop-up
// closed.
function jobsOnce({ name, look }: Testing, states: readonly State[]): Job[] {
  const catching = look.popUps.length > 0 ? [] : states.filter((state) => state.glideCaught);
  return [
    ...catching.map((state) => ({
      state,
      work: async () => {
        const glide = await glideCaught(name, state);
        return glide === null ? {} : { glide };
      },
    })),
    ...(look.controls.some((control) => control.name === MENU)
      ? [{ state: FILMED, work: () => menuDragged(name) }]
      : []),
    ...(look.popUps.length === 0 ? [] : [{ state: FILMED, work: () => popUpClosed(name) }]),
  ];
}

// Films `gesture` on a Screen, and where it lands unless it opens it; finds nothing if nothing is set off.
const gestureFilmed = (testing: Testing, gesture: Gesture, opens: Opens) =>
  onPage(FILMED, testing.name, async (page, gestures): Promise<Found> => {
    const { touches, make } = await gestureReadied(page, testing.name, gesture, opens, gestures);
    const of = { screen: testing.name, gesture: gesture.named };
    const report = await filmed(page, of, make, touches);
    if (report === null) {
      return {};
    }
    const film = [filmName(of), report] as const;
    return gesture.named === null ? { film } : { film, landing: await landedAt(page, testing, gesture.named) };
  });

// Where `gesture`, just made, landed on `page`.
async function landedAt(page: Page, { name, listed }: Testing, gesture: string): Promise<Landing> {
  await settled(page);
  const look = await looked(page);
  const told = keyOf(look);
  const on = [...listed].filter(([, each]) => keyOf(each) === told).map(([screen]) => screen);
  return { gesture, film: filmName({ screen: name, gesture }), on, told, shown: shownBy(look) };
}

// What the menu's button is named while the menu is closed.
const MENU = "Menu";
// Drags the menu's button on `name`, which it shows, to the screen's top left corner, then, with the page
// swiped to its top, back down; and finds how far, in CSS pixels, either moved what the page shows.
const menuDragged = (name: string) =>
  onPage(FILMED, name, async (page): Promise<Found> => {
    await directly(page, name);
    await settled(page);
    const box = await menuBox(page);
    const middle = ({ x, y, width, height }: Box) => ({ x: x + width / 2, y: y + height / 2 });
    const placeTop = () => page.evaluate(() => document.querySelector("main")?.getBoundingClientRect().top ?? 0);
    const movedAs = async (from: Box, to: Point) => {
      const was = await placeTop();
      await finger.drag(page, middle(from), to);
      await settled(page);
      return Math.abs((await placeTop()) - was);
    };
    const movedUp = await movedAs(box, { x: 0, y: 0 });
    const docked = await menuBox(page);
    const { width, height } = await page.evaluate(() => ({ width: innerWidth, height: innerHeight }));
    await finger.swipe(page, { x: width / 2, y: height / 4 }, { x: width / 2, y: height });
    await settled(page);
    return { docked, movedByDocking: Math.max(movedUp, await movedAs(docked, middle(box))) };
  });

// Where the menu's button is on `page`; fails where a finger can't drag it.
async function menuBox(page: Page): Promise<Box> {
  const box = await draggedBox(page, MENU);
  if (box === null) {
    throw new Error("the menu's button can be dragged");
  }
  return box;
}

// Closes the pop-up on top of `name`, or goes back from it, and finds the name of what it had shrunk to stand over, null
// if that is nothing a pop-up grows from.
const popUpClosed = (name: string) =>
  onPage(FILMED, name, async (page, gestures): Promise<Found> => {
    await directly(page, name);
    await settled(page);
    gestures.push("close its pop-up");
    const point =
      (await controlAt(page, "Back")) ?? (await controlAt(page, "Close menu")) ?? (await controlAt(page, "Close"));
    if (point === null) {
      throw new Error("a pop-up can always be closed");
    }
    await finger.tap(page, point);
    const closedInto = await page.evaluate(async (step) => {
      const tried = window as unknown as TryPage;
      const boxOf = (element: Element) => {
        const { left, top, right, bottom } = element.getBoundingClientRect();
        return [left, top, right, bottom];
      };
      await tried.stepped(0);
      const shrinking = [...document.querySelectorAll(".pop-up")].at(-1);
      let last: readonly number[] = [];
      while (tried.clock().moving()) {
        last = shrinking?.isConnected ? boxOf(shrinking) : last;
        await tried.stepped(step, true);
      }
      const under = [...document.querySelectorAll<HTMLElement>("[data-grown-from]")].find((element) =>
        boxOf(element).every((edge, at) => Math.abs(edge - (last[at] ?? Number.POSITIVE_INFINITY)) < 1),
      );
      return under?.dataset.grownFrom ?? null;
    }, 1 / STEPS_A_SECOND);
    return { closedInto };
  });
