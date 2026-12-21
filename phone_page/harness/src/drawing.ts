// Drawing every place exploring reached in each Stress state: each reached again on a page held in that state, a few
// at once, pictured as a Shot in each view, and read for what each view shows; and a glide caught as a Scene opens.

import type { Page } from "playwright";
import { pictureWritten, timed } from "./drawing_files";
import { type Arrived, type Reaching, tappedOn } from "./exploring";
import { finger, type MotionReport } from "./filming";
import {
  coveringIn,
  eachAtOnce,
  keptClosed,
  keyboardRaised,
  MOST_TIME,
  onPage,
  type State,
  settled,
  steppedUntil,
  tryPage,
} from "./phone";
import { coveringDrawn, scrolledTo, type ViewShown, viewShown } from "./views";

/** @public One place drawn in one Stress state, in one view: its Shot's file, and what it shows. */
export interface View extends ViewShown {
  readonly place: string;
  readonly state: string;
  readonly view: string;
  readonly shot: string;
}

/** @public A glide to new words, caught as a Scene opens in a Stress state that catches one: how far the finger swiped
 * the page back, where the page stood as the finger lifted and how far it could scroll, and where it stood once still,
 * in CSS pixels. */
export interface Glide {
  readonly scene: string;
  readonly state: string;
  readonly swiped: number;
  readonly lifted: number;
  readonly end: number;
  readonly still: number;
}

// Draws every place reached in each of `states` it can be drawn in, a few at once, picturing each for a person to look
// at, and gives what each view shows, and each glide caught.
export async function drawEvery(
  explored: Reaching,
  scenes: readonly string[],
  states: readonly State[],
): Promise<{ readonly views: View[]; readonly glides: Glide[] }> {
  // The keyboard comes up only where there is a text field.
  const drawing = states.map((state) => ({
    state,
    places: explored.reached.filter((place) => place.look.fields.length > 0 || !state.keyboard),
  }));
  const drawn = new Map<State, Map<Arrived, View[]>>(states.map((state) => [state, new Map()]));
  const caught = new Map<string, Glide>();
  const catching = states
    .filter((state) => state.glideCaught)
    .flatMap((state) => scenes.map((scene) => ({ state, scene })));
  // Each page is kept drawing in its state while any place is left to draw in it, so few are opened; a page left idle
  // as its worker moves on to another state is closed.
  await timed("drawing", async () => {
    await eachAtOnce(
      [
        ...catching.map(({ state, scene }) => ({ state, scene, chain: [] })),
        ...drawing.flatMap(({ state, places }) =>
          chainsOf(state, places, explored.films).map((chain) => ({ state, scene: null, chain })),
        ),
      ],
      async ({ state, scene: catchingIn, chain }, leaving: State | undefined) => {
        if (leaving !== undefined) {
          await keptClosed((other) => other.name === leaving.name);
        }
        if (catchingIn !== null) {
          const glide = await glideCaught(catchingIn, state);
          if (glide !== null) {
            caught.set(`${catchingIn} | ${state.name}`, glide);
          }
          return;
        }
        const [first] = chain;
        if (first === undefined) {
          throw new Error("A chain of places has a first");
        }
        const scene = `${first.scene}${state.figures.sceneEnding}`;
        await onPage(state, scene, async (page, gestures) => {
          // Whether drawing left the page otherwise than as reached, so the next place is reached afresh.
          let changed = true;
          for (const place of chain) {
            if (changed) {
              gestures.splice(0);
              await page.goto(tryPage(scene));
              await settled(page);
              for (const at of place.taps) {
                await tappedOn(page, at, gestures);
              }
            } else {
              await tappedOn(page, place.taps.at(-1) ?? 0, gestures);
            }
            const views = await drawnIn(page, place, gestures, state);
            drawn.get(state)?.set(place, views);
            changed = state.keyboard || state.scrolled.length > 0;
          }
        });
      },
      ({ state }) => state,
    );
    await keptClosed();
  });
  return {
    views: drawing.flatMap(({ state, places }) => places.flatMap((place) => drawn.get(state)?.get(place) ?? [])),
    glides: catching.flatMap(({ state, scene }) => caught.get(`${scene} | ${state.name}`) ?? []),
  };
}

// The places of `places` to draw in `state` on one page each, in turn, each next one tap on from the one before; a
// chain ends at a place drawing changes: one with the keyboard up, scrolled, or moving for good.
function chainsOf(state: State, places: readonly Arrived[], films: ReadonlyMap<string, MotionReport>): Arrived[][] {
  if (state.keyboard || state.scrolled.length > 0) {
    return places.map((place) => [place]);
  }
  const way = (scene: string, taps: readonly number[]) => JSON.stringify([scene, taps]);
  const byWay = new Map(places.map((place) => [way(place.scene, place.taps), place]));
  const next = new Map<Arrived | undefined, Arrived[]>();
  for (const place of places) {
    const from = place.taps.length === 0 ? undefined : byWay.get(way(place.scene, place.taps.slice(0, -1)));
    const after = from !== undefined && films.get(from.film)?.loop === null ? from : undefined;
    next.set(after, [...(next.get(after) ?? []), place]);
  }
  const chains: Arrived[][] = [];
  const chainFrom = (start: Arrived) => {
    const chain = [start];
    chains.push(chain);
    for (let at = start, [after, ...others] = next.get(at) ?? []; after !== undefined; ) {
      others.forEach(chainFrom);
      chain.push(after);
      at = after;
      [after, ...others] = next.get(at) ?? [];
    }
  };
  (next.get(undefined) ?? []).forEach(chainFrom);
  return chains;
}

// Draws `place`, reached on `page` by `gestures`, in `state`, and in each view scrolled; pictures each for a person
// to look at, and gives what each shows.
async function drawnIn(
  page: Page,
  { name, scene }: Arrived,
  gestures: readonly string[],
  state: State,
): Promise<View[]> {
  if (state.keyboard) {
    await keyboardRaised(page, state);
  }
  const views: View[] = [];
  for (const view of [{ name: state.name, to: null }, ...state.scrolled]) {
    if (view.to !== null) {
      if (!(await page.evaluate(scrolledTo, view.to))) {
        continue;
      }
      await settled(page);
    }
    const covering = coveringIn(state);
    await page.evaluate(coveringDrawn, covering);
    const shot = await pictureWritten(
      { kind: "Shot", name: `${name} -- ${view.name}`, scene, taps: [...gestures] },
      await page.screenshot(),
    );
    await page.evaluate(coveringDrawn, null);
    views.push({
      place: name,
      state: state.name,
      view: view.name,
      shot,
      ...(await viewShown(page, state, view.to === null)),
    });
  }
  return views;
}

// Opens `scene` in `state` and, as it loads, steps its time on only until it glides down to new words, then swipes the
// page back a third of the screen down from a sixth, as a reader catching it; null if it never glides.
async function glideCaught(scene: string, state: State): Promise<Glide | null> {
  const opened = `${scene}${state.figures.sceneEnding}`;
  return await onPage(state, opened, async (page) => {
    await page.goto(tryPage(opened));
    if (!(await steppedUntil(page, "gliding", MOST_TIME))) {
      return null;
    }
    const scrolled = () =>
      page.evaluate(() => ({ at: window.scrollY, end: document.documentElement.scrollHeight - window.innerHeight }));
    const { width, height } = page.viewportSize() ?? { width: 0, height: 0 };
    const [from, to] = [height / 3, height / 2];
    await finger.swipe(page, { x: width / 2, y: from }, { x: width / 2, y: to });
    const lifted = await scrolled();
    await settled(page);
    return {
      scene,
      state: state.name,
      swiped: to - from,
      lifted: lifted.at,
      end: lifted.end,
      still: (await scrolled()).at,
    };
  });
}
