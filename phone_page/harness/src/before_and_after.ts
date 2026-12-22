// What a change did to a Screen, found by opening it on two try pages, before the change and after, the same way: how it
// stands still in each Stress state, and what opening, each tap, waiting and each loop moves. Each changed Screen gets
// its stills and one Before-and-after clip.

import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFile, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { promisify } from "node:util";
import type { Page } from "playwright";
import { inEachView } from "./drawing";
import { plainly } from "./drawing_files";
import { type Frame, filmName, loopPlayed, played } from "./filming";
import { type Look, looked } from "./looking";
import { directly } from "./opening";
import {
  eachInItsState,
  FILMED,
  NO_SCENE,
  onPage,
  type Picture,
  type State,
  settled,
  stateOf,
  TRY_FILES,
  tryPage,
} from "./phone";
import { type Gesture, gestureReadied, gesturesOn, isDrawnIn } from "./screens";
import { AT_REST, STATES } from "./stress_states";

// Where the Before-and-after clips, the stills and their index go; the Harness runs from the repository's root.
const FOLDER = "phone_page/before-and-after";

const SIDES = ["before", "after"] as const;
type Side = (typeof SIDES)[number];
type BySide<Of> = Readonly<Partial<Record<Side, Of>>>;
// What `of` gives for each side, leaving out a side it gives nothing for.
const bySide = <Of>(of: (side: Side) => Of | undefined): BySide<Of> =>
  Object.fromEntries(SIDES.map((side) => [side, of(side)]).filter(([, its]) => its !== undefined));

/** @public One changed Screen, or one new since the page before; its Before-and-after clip, and its still in each view that
 * changed, or at rest where none did, by file name from phone_page/before-and-after; and each motion that changed. */
export interface Changed {
  readonly screen: string;
  readonly isNew: boolean;
  readonly beforeAndAfterClip: string;
  readonly stills: readonly (BySide<string> & { readonly view: string })[];
  readonly motions: readonly string[];
}

/** @public One Screen compared: what changed, null if nothing did; or why it couldn't be compared. */
export type Compared = { readonly screen: string } & (
  | { readonly change: Changed | null }
  | { readonly failure: unknown }
);

// A Screen's still in one view on one side: its file and that file's digest.
interface Still {
  readonly file: string;
  readonly digest: string;
}
// One motion on one side: every animation set off, for how many frames, and each frame pictured, by its digest.
interface Motion {
  readonly animations: Frame["animations"];
  readonly frames: number;
  readonly pictures: readonly string[];
}
// What makes one motion: a gesture, or, once it ended, one loop of what it leaves moving for good.
interface Moves {
  readonly gesture: Gesture;
  readonly forGood: boolean;
}
// One part of a Before-and-after clip: what it is of, and its frames' files on each side, one where it stands still.
type Part = BySide<readonly string[]> & { readonly says: string };

/** @public Compares each of `screens`, Screens on this tree's list, on the try page built in the folder `site` with this tree's,
 * making each changed one's Before-and-after clip with the program `clipMaker`, and gives each as it is compared. */
export async function* screensCompared(
  screens: readonly string[],
  site: string,
  clipMaker: string,
): AsyncGenerator<Compared> {
  await rm(FOLDER, { recursive: true, force: true });
  await mkdir(FOLDER, { recursive: true });
  const before = await screensBefore(site);
  const changes: Changed[] = [];
  for (const screen of screens) {
    const sites = { ...(before.has(screen) ? { before: site } : {}), after: TRY_FILES };
    const compared: Compared = await screenCompared(screen, sites, clipMaker).then(
      (change) => ({ screen, change }),
      (failure: unknown) => ({ screen, failure }),
    );
    if ("change" in compared && compared.change !== null) {
      changes.push(compared.change);
    }
    yield compared;
  }
  await writeFile(`${FOLDER}/index.json`, `${JSON.stringify(changes, null, 2)}\n`);
}

// What changed on one Screen, on each side that has it; null if nothing did.
async function screenCompared(screen: string, sites: Sites, clipMaker: string): Promise<Changed | null> {
  const work = await mkdtemp(`${tmpdir()}/voicewell-before-and-after-`);
  try {
    const looks = await looksOf(screen, sites);
    const drawn = await stillsDrawn(screen, sites, looks, work);
    // Where one side has nothing to scroll or type in, how it stands instead.
    const views = [...drawn].map(([view, its]) => ({
      view,
      ...bySide((side) => its[side] ?? drawn.get(standingIn(view))?.[side]),
    }));
    const differing = views.filter(({ before, after }) => before?.digest !== after?.digest);
    const moved = await motionsChanged(screen, sites, looks, work);
    if (differing.length === 0 && moved.length === 0) {
      return null;
    }
    const shown = differing.length > 0 ? differing : views.slice(0, 1);
    return await clipMade({ screen, isNew: looks.before === undefined, views: shown, moved }, work, clipMaker);
  } finally {
    await rm(work, { recursive: true, force: true });
  }
}

// The view of the Stress state `view` is scrolled in, or at rest.
const standingIn = (view: string) =>
  (STATES.find(({ scrolled }) => scrolled.some(({ name }) => name === view)) ?? AT_REST).name;

// The try page each side is on, and how the Screen looks there once opened: none before, for a new Screen.
type Sites = BySide<string>;
type Looks = BySide<Look>;

const digestOf = (contents: Uint8Array | string) => createHash("sha256").update(contents).digest("hex");

// Does `work` on `screen` for each of `all`, many at once, each on a page in its own state, told the gestures made on it.
const eachOnItsPage = <Each extends { readonly state: State }, Gives>(
  screen: string,
  all: readonly Each[],
  work: (page: Page, each: Each, gestures: string[]) => Promise<Gives>,
) => eachInItsState(all, (each) => onPage(each.state, screen, (page, gestures) => work(page, each, gestures)));

// `state` on each side that has the Screen.
const onEachSide = (sites: Sites, state: State) =>
  SIDES.flatMap((side) => {
    const site = sites[side];
    return site === undefined ? [] : [{ side, state: { ...state, site } }];
  });

// The name of every Screen the page before offers.
async function screensBefore(site: string): Promise<ReadonlySet<string>> {
  const [names = []] = await eachOnItsPage("the picker", [{ state: { ...FILMED, site } }], async (page) => {
    await page.goto(tryPage(NO_SCENE));
    if (!(await page.evaluate(() => "sceneOpened" in window))) {
      throw new Error("the page before can't be opened on a Screen directly: name a commit from 3c3b3583 (#1175) on");
    }
    await settled(page);
    return await page.getByRole("button").allTextContents();
  });
  return new Set(names);
}

// How the Screen looks once opened, on each side that has it.
async function looksOf(screen: string, sites: Sites): Promise<Looks> {
  const jobs = onEachSide(sites, FILMED);
  const looks = await eachOnItsPage(screen, jobs, async (page) => {
    await directly(page, screen);
    await settled(page);
    return await looked(page);
  });
  return bySide((side) => looks[jobs.findIndex((job) => job.side === side)]);
}

// The Screen's still on each side, by view, at rest first, the keyboard up only where there is a text field.
async function stillsDrawn(
  screen: string,
  sites: Sites,
  looks: Looks,
  work: string,
): Promise<ReadonlyMap<string, BySide<Still>>> {
  const jobs = STATES.flatMap((stress) =>
    onEachSide(sites, { ...stateOf(stress), pixels: 2 }).filter(({ side, state }) => {
      const look = looks[side];
      return look !== undefined && isDrawnIn(state, look);
    }),
  );
  const drawn = await eachOnItsPage(screen, jobs, async (page, { side, state }) => {
    await directly(page, `${screen}${state.figures.sceneEnding}`);
    await settled(page);
    return await inEachView(page, state, async (view) => {
      const picture = await page.screenshot();
      const file = `${work}/${plainly(`${view} ${side}`)}.png`;
      await writeFile(file, picture);
      return { side, view, still: { file, digest: digestOf(picture) } };
    });
  });
  const views = new Map<string, BySide<Still>>();
  for (const { side, view, still } of drawn.flat()) {
    views.set(view, { ...views.get(view), [side]: still });
  }
  return views;
}

// One motion, and what makes it on each side that has it.
interface Named {
  readonly name: string;
  readonly makes: BySide<Moves>;
}

// Each motion that changed, if both sides have the Screen, every frame of it pictured, by file, on each side that makes
// it. Each is made picturing a few frames, and those that seem changed again, so only a few are filmed whole.
async function motionsChanged(
  screen: string,
  sites: Sites,
  { before, after }: Looks,
  work: string,
): Promise<{ readonly name: string; readonly files: BySide<readonly string[]> }[]> {
  if (before === undefined || after === undefined) {
    return [];
  }
  const makes = { before: motionsOf(before), after: motionsOf(after) };
  const all = [...new Set([...makes.after.keys(), ...makes.before.keys()])].map((name) => ({
    name,
    makes: bySide((side) => makes[side].get(name)),
  }));
  const made = await madeOnEachSide(screen, all, sites, null);
  const seeming = all.flatMap((named, at) => {
    const motion = made[at] ?? {};
    return motionDiffers(motion.before, motion.after) ? [{ named, motion }] : [];
  });
  // One gesture often makes a motion another has on the same Screen, such as each language closing the list: animated
  // otherwise than before in the same way, only the first is shown.
  const shown = seeming.filter(
    ({ motion }, at) =>
      animatedAlike(motion.before, motion.after) ||
      !seeming.slice(0, at).some((each) => SIDES.every((side) => animatedAlike(each.motion[side], motion[side]))),
  );
  const filmed = await madeOnEachSide(
    screen,
    shown.map(({ named }) => named),
    sites,
    work,
  );
  return shown.flatMap(({ named: { name } }, at) => {
    const { before, after } = filmed[at] ?? {};
    // What is animated otherwise but looks the same in every frame didn't change.
    return before?.pictures.join() === after?.pictures.join() || !motionDiffers(before, after)
      ? []
      : [{ name, files: bySide((side) => filmed[at]?.[side]?.files) }];
  });
}

// Makes each of `all` on each side that has it: picturing a few frames or, given a folder `work`, every frame, kept
// there; a side where nothing moves is left out.
async function madeOnEachSide(
  screen: string,
  all: readonly Named[],
  sites: Sites,
  work: string | null,
): Promise<BySide<Motion & { readonly files: readonly string[] }>[]> {
  const jobs = all.flatMap(({ makes }, motion) =>
    onEachSide(sites, { ...FILMED, pixels: work === null ? 1 : 2 }).flatMap(({ side, state }) => {
      const make = makes[side];
      return make === undefined ? [] : [{ motion, side, make, state }];
    }),
  );
  const made = await eachOnItsPage(screen, jobs, async (page, { motion, side, make }, gestures) => {
    const its = await moved(page, screen, make, work !== null, gestures);
    if (its === null) {
      return undefined;
    }
    const pictures = [...its.pictures.values()];
    const files = work === null ? [] : pictures.map((_, frame) => `${work}/motion-${motion}-${side}-${frame}.png`);
    await Promise.all(files.map((file, frame) => writeFile(file, pictures[frame] as Picture)));
    return {
      animations: its.frames.flatMap((frame) => frame.animations),
      frames: its.frames.length,
      pictures: pictures.map(digestOf),
      files,
    };
  });
  return all.map((_, motion) =>
    bySide((side) => made[jobs.findIndex((job) => job.motion === motion && job.side === side)]),
  );
}

// How far, in CSS pixels, a motion may start or end from where it did and still be the same motion on a page laid out a
// little otherwise: about a row's height; guessed.
const SAME_WAY = 50;

// Whether two motions are animated the same: for as long, each animation timed and eased the same, going the same way.
function animatedAlike(one: Motion | undefined, other: Motion | undefined): boolean {
  if (one === undefined || other === undefined) {
    return one === other;
  }
  const holds = (all: Motion, some: Motion) =>
    some.animations.every(({ as, far }) =>
      all.animations.some(
        (each) =>
          each.as === as &&
          each.far.length === far.length &&
          far.every((number, at) => Math.abs(number - (each.far[at] ?? 0)) <= SAME_WAY),
      ),
    );
  return one.frames === other.frames && holds(one, other) && holds(other, one);
}

// Whether a motion itself changed: it is animated otherwise, or looks otherwise between a beginning and an end that look
// the same; where only those look otherwise, the stills show it.
function motionDiffers(before: Motion | undefined, after: Motion | undefined): boolean {
  const ends = [before, after].map((motion) => [motion?.pictures[0], motion?.pictures.at(-1)].join());
  return !animatedAlike(before, after) || (ends[0] === ends[1] && before?.pictures.join() !== after?.pictures.join());
}

// Every motion a Screen that looks as `look` may make, by name.
const motionsOf = (look: Look): ReadonlyMap<string, Moves> =>
  new Map(
    gesturesOn(look).flatMap((gesture): (readonly [string, Moves])[] =>
      gesture.kind === "open"
        ? [
            ["opening", { gesture, forGood: false }],
            ["always moving", { gesture, forGood: true }],
          ]
        : [[gesture.kind === "wait" ? "waiting" : gesture.named, { gesture, forGood: false }]],
    ),
  );

// Makes the motion `moves` on `screen`, picturing `every` frame or a few; null if nothing moves.
async function moved(
  page: Page,
  screen: string,
  { gesture, forGood }: Moves,
  every: boolean,
  gestures: string[],
): Promise<{ readonly frames: readonly Frame[]; readonly pictures: ReadonlyMap<number, Picture> } | null> {
  const { make } = await gestureReadied(page, screen, gesture, directly, gestures);
  if (!(await make())) {
    return null;
  }
  // How a pop-up closes is for a Screen's test to measure.
  const whole = await played(page, filmName({ screen, gesture: gesture.named }), every && !forGood, async () => null);
  if (!forGood) {
    return whole;
  }
  return whole.after.loop === 0 ? null : await loopPlayed(page, whole.after, every);
}

// Makes a changed Screen's Before-and-after clip and puts its stills beside it: how it stands still, as the phone usually is if
// that changed, then each motion.
async function clipMade(
  {
    screen,
    isNew,
    views,
    moved,
  }: {
    readonly screen: string;
    readonly isNew: boolean;
    readonly views: readonly (BySide<Still> & { readonly view: string })[];
    readonly moved: readonly { readonly name: string; readonly files: BySide<readonly string[]> }[];
  },
  work: string,
  clipMaker: string,
): Promise<Changed> {
  const named = plainly(screen);
  const stills = await Promise.all(
    views.map(async ({ view, ...its }) => {
      const files = bySide((side) => its[side] && `${named}.${plainly(view)}.${side}.png`);
      await Promise.all(
        SIDES.map(async (side) => {
          const [still, file] = [its[side], files[side]];
          return still && file && (await copyFile(still.file, `${FOLDER}/${file}`));
        }),
      );
      return { view, ...files };
    }),
  );
  const usual = STATES.filter(({ name }) => name === AT_REST.name).flatMap((state) => [
    state.name,
    ...state.scrolled.map(({ name }) => name),
  ]);
  const usually = views.filter(({ view }) => usual.includes(view));
  const parts: Part[] = [
    ...(usually.length > 0 ? usually : views).map((its) => ({
      says: its.view === AT_REST.name ? "Standing still" : `Standing still, ${its.view}`,
      ...bySide((side) => its[side] && [its[side].file]),
    })),
    ...moved.map(({ name, files }) => ({ says: `${name.charAt(0).toUpperCase()}${name.slice(1)}`, ...files })),
  ];
  const clip = `${named}.mp4`;
  await writeFile(`${work}/parts.json`, JSON.stringify(parts));
  // Made apart, as macOS leaves its own working files beside a Before-and-after clip.
  await promisify(execFile)(clipMaker, [`${work}/parts.json`, `${work}/${clip}`]);
  await copyFile(`${work}/${clip}`, `${FOLDER}/${clip}`);
  return { screen, isNew, beforeAndAfterClip: clip, stills, motions: moved.map(({ name }) => name) };
}
