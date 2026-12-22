// What a change did to each Screen, found by opening every Screen on two try pages, before it and after, the same way:
// how it stands still in each Stress state, and what opening, each tap, waiting and each loop moves. Each changed
// Screen gets its stills and one Before-and-after clip.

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
  eachAtOnce,
  eachInItsState,
  FIGURES,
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

/** @public One changed Screen: the side that lacks it, if one does; its Before-and-after clip, and its still in each view that changed,
 * or at rest where none did, by file name from phone_page/before-and-after; and each motion that changed. */
export interface Changed {
  readonly screen: string;
  readonly missing: Side | null;
  readonly beforeAndAfterClip: string;
  readonly stills: readonly (BySide<string> & { readonly view: string })[];
  readonly motions: readonly string[];
}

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

/** @public Compares the try page built in the folder `site` with this tree's, making each changed Screen's Before-and-after clip with the
 * program `clipMaker`, and gives each, in the list's order, and how many Screens either side has. */
export async function beforeAndAfter(
  site: string,
  clipMaker: string,
): Promise<{ readonly changed: readonly Changed[]; readonly screens: number }> {
  await rm(FOLDER, { recursive: true, force: true });
  await mkdir(FOLDER, { recursive: true });
  const work = await mkdtemp(`${tmpdir()}/voicewell-before-and-after-`);
  try {
    const sites = { before: site, after: TRY_FILES };
    const looks = await eachScreenLooked(sites);
    const screens = [...new Set([...looks.after.keys(), ...looks.before.keys()])];
    const stills = await stillsDrawn(sites, looks, work);
    const motions = await motionsChanged(sites, looks, work);
    const changed = screens.flatMap((screen) => {
      const missing = SIDES.find((side) => !looks[side].has(screen)) ?? null;
      const drawn = stills.get(screen);
      // Where one side has nothing to scroll or type in, how it stands instead.
      const views = [...(drawn ?? [])].map(([view, its]) => ({
        view,
        ...bySide((side) => its[side] ?? drawn?.get(standingIn(view))?.[side]),
      }));
      const differing = views.filter(({ before, after }) => before?.digest !== after?.digest);
      const moved = motions.filter((motion) => motion.screen === screen);
      return missing === null && differing.length === 0 && moved.length === 0
        ? []
        : [{ screen, missing, views: differing.length > 0 ? differing : views.slice(0, 1), moved }];
    });
    const clips = await clipsMade(changed, work, clipMaker);
    await writeFile(`${FOLDER}/index.json`, `${JSON.stringify(clips, null, 2)}\n`);
    return { changed: clips, screens: screens.length };
  } finally {
    await rm(work, { recursive: true, force: true });
  }
}

// The view of the Stress state `view` is scrolled in, or at rest.
const standingIn = (view: string) =>
  (STATES.find(({ scrolled }) => scrolled.some(({ name }) => name === view)) ?? AT_REST).name;

type Sites = Readonly<Record<Side, string>>;
type Looks = Readonly<Record<Side, ReadonlyMap<string, Look>>>;

const digestOf = (contents: Uint8Array | string) => createHash("sha256").update(contents).digest("hex");

// Does `work` on each of `all`, many at once, each on a page in its own state, told the gestures made on it.
const eachOnItsPage = <Each extends { readonly state: State; readonly screen: string }, Gives>(
  all: readonly Each[],
  work: (page: Page, each: Each, gestures: string[]) => Promise<Gives>,
) => eachInItsState(all, (each) => onPage(each.state, each.screen, (page, gestures) => work(page, each, gestures)));

// How each Screen each side's picker offers looks once opened.
async function eachScreenLooked(sites: Sites): Promise<Looks> {
  const states = SIDES.map((side) => ({ side, state: { ...FILMED, site: sites[side] }, screen: "the picker" }));
  const offered = await eachOnItsPage(states, async (page, { side, state }) => {
    await page.goto(tryPage(NO_SCENE));
    if (!(await page.evaluate(() => "sceneOpened" in window))) {
      throw new Error(`the page ${side} can't be opened on a Screen directly: name a commit from 3c3b3583 (#1175) on`);
    }
    await settled(page);
    const names = await page.getByRole("button").allTextContents();
    return names
      .filter((name) => !name.endsWith(FIGURES.longest.sceneEnding))
      .map((screen) => ({ side, state, screen }));
  });
  const all = offered.flat();
  const looks = await eachOnItsPage(all, async (page, { screen }) => {
    await directly(page, screen);
    await settled(page);
    return await looked(page);
  });
  const lookedOn = (side: Side) =>
    new Map(all.flatMap((each, at) => (each.side === side ? [[each.screen, looks[at] as Look] as const] : [])));
  return { before: lookedOn("before"), after: lookedOn("after") };
}

// Every Screen's still on each side, by Screen and view, at rest first, the keyboard up only where there is a text field.
async function stillsDrawn(
  sites: Sites,
  looks: Looks,
  work: string,
): Promise<ReadonlyMap<string, ReadonlyMap<string, BySide<Still>>>> {
  const jobs = STATES.flatMap((stress) =>
    SIDES.flatMap((side) => {
      const state: State = { ...stateOf(stress), pixels: 2, site: sites[side] };
      return [...looks[side]].filter(([, look]) => isDrawnIn(state, look)).map(([screen]) => ({ side, state, screen }));
    }),
  );
  const drawn = await eachOnItsPage(jobs, async (page, { side, state, screen }) => {
    const opened = `${screen}${state.figures.sceneEnding}`;
    await directly(page, opened);
    await settled(page);
    return await inEachView(page, state, async (view) => {
      const picture = await page.screenshot();
      const file = `${work}/${plainly(`${screen} ${view} ${side}`)}.png`;
      await writeFile(file, picture);
      return { side, screen, view, still: { file, digest: digestOf(picture) } };
    });
  });
  const stills = new Map<string, Map<string, BySide<Still>>>();
  for (const { side, screen, view, still } of drawn.flat()) {
    const views = stills.get(screen) ?? new Map<string, BySide<Still>>();
    stills.set(screen, views.set(view, { ...views.get(view), [side]: still }));
  }
  return stills;
}

// One motion of a Screen, and what makes it on each side that has it.
interface Named {
  readonly screen: string;
  readonly name: string;
  readonly makes: BySide<Moves>;
}

// Each motion that changed on a Screen both sides have, every frame of it pictured, by file, on each side that makes it.
// Each is made picturing a few frames, and those that seem changed again, so only a few are filmed whole.
async function motionsChanged(
  sites: Sites,
  looks: Looks,
  work: string,
): Promise<{ readonly screen: string; readonly name: string; readonly files: BySide<readonly string[]> }[]> {
  const all = [...looks.after].flatMap(([screen, after]) => {
    const before = looks.before.get(screen);
    if (before === undefined) {
      return [];
    }
    const makes = { before: motionsOf(before), after: motionsOf(after) };
    const names = new Set([...makes.after.keys(), ...makes.before.keys()]);
    return [...names].map((name) => ({ screen, name, makes: bySide((side) => makes[side].get(name)) }));
  });
  const made = await madeOnEachSide(all, sites, null);
  const seeming = all.flatMap((named, at) => {
    const [motion, screen] = [made[at] ?? {}, named.screen];
    return motionDiffers(motion.before, motion.after) ? [{ named, motion, screen }] : [];
  });
  // One gesture often makes a motion another has on the same Screen, such as each language closing the list: animated
  // otherwise than before in the same way, only the first is shown.
  const shown = seeming.filter(
    ({ motion, screen }, at) =>
      animatedAlike(motion.before, motion.after) ||
      !seeming
        .slice(0, at)
        .some(
          (each) => each.screen === screen && SIDES.every((side) => animatedAlike(each.motion[side], motion[side])),
        ),
  );
  const filmed = await madeOnEachSide(
    shown.map(({ named }) => named),
    sites,
    work,
  );
  return shown.flatMap(({ named: { screen, name } }, at) => {
    const { before, after } = filmed[at] ?? {};
    // What is animated otherwise but looks the same in every frame didn't change.
    return before?.pictures.join() === after?.pictures.join() || !motionDiffers(before, after)
      ? []
      : [{ screen, name, files: bySide((side) => filmed[at]?.[side]?.files) }];
  });
}

// Makes each of `all` on each side that has it: picturing a few frames or, given a folder `work`, every frame, kept
// there; a side where nothing moves is left out.
async function madeOnEachSide(
  all: readonly Named[],
  sites: Sites,
  work: string | null,
): Promise<BySide<Motion & { readonly files: readonly string[] }>[]> {
  const jobs = all.flatMap(({ screen, makes }, motion) =>
    SIDES.flatMap((side) => {
      const [make, pixels] = [makes[side], work === null ? (1 as const) : (2 as const)];
      return make === undefined
        ? []
        : [{ motion, screen, side, make, state: { ...FILMED, pixels, site: sites[side] } }];
    }),
  );
  const made = await eachOnItsPage(jobs, async (page, { motion, screen, side, make }, gestures) => {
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

// Makes each changed Screen's Before-and-after clip and puts its stills beside it: how it stands still, as the phone usually is if that
// changed, then each motion.
async function clipsMade(
  changed: readonly {
    readonly screen: string;
    readonly missing: Side | null;
    readonly views: readonly (BySide<Still> & { readonly view: string })[];
    readonly moved: readonly { readonly name: string; readonly files: BySide<readonly string[]> }[];
  }[],
  work: string,
  clipMaker: string,
): Promise<Changed[]> {
  const usual = STATES.filter(({ name }) => name === AT_REST.name).flatMap((state) => [
    state.name,
    ...state.scrolled.map(({ name }) => name),
  ]);
  const numbered = changed.map((each, at) => ({
    ...each,
    file: `${String(at + 1).padStart(2, "0")}-${plainly(each.screen)}`,
  }));
  return await eachAtOnce(numbered, async ({ screen, missing, views, moved, file }) => {
    const stills = views.map(({ view, ...its }) => ({
      view,
      ...bySide((side) => its[side] && `${file}.${plainly(view)}.${side}.png`),
    }));
    await Promise.all(
      views.flatMap((its, at) =>
        SIDES.map(async (side) => {
          const [still, name] = [its[side], stills[at]?.[side]];
          return still && name && (await copyFile(still.file, `${FOLDER}/${name}`));
        }),
      ),
    );
    const usually = views.filter(({ view }) => usual.includes(view));
    const parts: Part[] = [
      ...(usually.length > 0 ? usually : views).map((its) => ({
        says: its.view === AT_REST.name ? "Standing still" : `Standing still, ${its.view}`,
        ...bySide((side) => its[side] && [its[side].file]),
      })),
      ...moved.map(({ name, files }) => ({ says: `${name.charAt(0).toUpperCase()}${name.slice(1)}`, ...files })),
    ];
    // Made apart, as macOS leaves its own working files beside a Before-and-after clip.
    await writeFile(`${work}/${file}.json`, JSON.stringify(parts));
    await promisify(execFile)(clipMaker, [`${work}/${file}.json`, `${work}/${file}.mp4`]);
    await copyFile(`${work}/${file}.mp4`, `${FOLDER}/${file}.mp4`);
    return { screen, missing, beforeAndAfterClip: `${file}.mp4`, stills, motions: moved.map(({ name }) => name) };
  });
}
