// Drawing a Screen in a Stress state: opened on a page held in that state, pictured as a Shot in each view, and read
// for what each view shows; and a glide caught as it opens.

import type { Page } from "playwright";
import { pictureWritten } from "./drawing_files";
import { finger } from "./filming";
import { directly, type Opens } from "./opening";
import { coveringIn, keyboardRaised, MOST_TIME, onPage, type State, settled, steppedUntil } from "./phone";
import { coveringDrawn, scrolledTo, type ViewShown, viewShown } from "./views";

/** @public One Screen drawn in one Stress state, in one view: its Shot's file, and what it shows. */
export interface View extends ViewShown {
  readonly state: string;
  readonly view: string;
  readonly shot: string;
}

/** @public A glide to new words, caught as a Screen opens in a Stress state that catches one: how far the finger swiped
 * the page back, where the page stood as the finger lifted and how far it could scroll, and where it stood once still,
 * in CSS pixels. */
export interface Glide {
  readonly state: string;
  readonly swiped: number;
  readonly lifted: number;
  readonly end: number;
  readonly still: number;
}

// Draws `screen`, opened as `opens` does, in `state`, and in each view scrolled; pictures each for a person to look at,
// and gives what each shows.
export async function drawnIn(screen: string, state: State, opens: Opens): Promise<View[]> {
  const opened = `${screen}${state.figures.sceneEnding}`;
  return await onPage(state, opened, async (page) => {
    await opens(page, opened);
    await settled(page);
    return await viewsDrawn(page, screen, state);
  });
}

async function viewsDrawn(page: Page, screen: string, state: State): Promise<View[]> {
  return await inEachView(page, state, async (view, opens) => {
    const covering = coveringIn(state);
    await page.evaluate(coveringDrawn, covering);
    const shot = await pictureWritten(
      { kind: "Shot", name: `${screen} -- ${view}`, screen, gesture: null },
      await page.screenshot(),
    );
    await page.evaluate(coveringDrawn, null);
    return { state: state.name, view, shot, ...(await viewShown(page, state, opens)) };
  });
}

// Does `work` in each view `state` has of a Screen open on `page`, told the view's name and whether it is as the Screen
// opens: the keyboard up if the state has it, then scrolled each way the page can be.
export async function inEachView<Gives>(
  page: Page,
  state: State,
  work: (view: string, opens: boolean) => Promise<Gives>,
): Promise<Gives[]> {
  if (state.keyboard) {
    await keyboardRaised(page, state);
  }
  const given = [await work(state.name, true)];
  for (const { name, to } of state.scrolled) {
    if (await page.evaluate(scrolledTo, to)) {
      await settled(page);
      given.push(await work(name, false));
    }
  }
  return given;
}

// Opens `screen` in `state`, stepping its time on only until it glides down to new words, then swipes the page back a
// third of the screen down from a sixth, as a reader catching it; null if it never glides.
export async function glideCaught(screen: string, state: State): Promise<Glide | null> {
  const opened = `${screen}${state.figures.sceneEnding}`;
  return await onPage(state, opened, async (page) => {
    await directly(page, opened);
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
      state: state.name,
      swiped: to - from,
      lifted: lifted.at,
      end: lifted.end,
      still: (await scrolled()).at,
    };
  });
}
