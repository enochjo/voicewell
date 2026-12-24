// The try page's front door: the Phone page in the Scripted World, open on the Scene its address names; or, naming none
// there is, the picker, every Screen by its Scene's name, each opening the page on it without loading again.
import { createRoot } from "react-dom/client";
import { openPage } from "../../page/src/page";
import { QuietButton } from "../../page/src/parts/parts";
import { realClock } from "../../page/src/world/clock";
import { SCENES } from "./scenes";
import { type SceneNamed, type ScriptedWorld, scriptedWorld } from "./scripted_world";
import { type SteppedClock, steppedClock } from "./stepped_clock";
import "../../page/src/page.css";

// The clock the page now open moves by; and what closes it, or the picker.
let clock: SteppedClock = steppedClock();
let close = () => {};
// The World it is in, null on the picker.
let world: ScriptedWorld | null = null;
// A check steps the page's time itself, having said so before the page loads; on a phone, time keeps up with the
// phone's own, frame by frame, stepping motion on the page's thread, which may judder where the shipped page doesn't.
if (!("timeStepped" in window)) {
  let last: number | null = null;
  realClock.frames((now) => {
    clock.step(now - (last ?? now));
    last = now;
  });
}

// Opens the page on the Scene `named`, or the picker for null, in place of whatever was open, as if loaded
// afresh: at its top, its clock at 0.
function sceneOpened(named: SceneNamed | null): void {
  close();
  window.scrollTo(0, 0);
  clock = steppedClock();
  const scene = SCENES.find(({ name, figures }) => name === named?.name && figures === named.figures);
  if (scene === undefined) {
    const root = createRoot(document.getElementById("page") as HTMLElement);
    root.render(<Picker />);
    world = null;
    close = () => root.unmount();
  } else {
    world = scriptedWorld(scene, clock);
    close = openPage(world.made);
  }
}

// Every Screen by name, in the Phone page's own look.
function Picker() {
  return (
    <main className="place">
      <h1 className="sentence">Pick a Screen, then keep tapping</h1>
      {SCENES.map(({ name, figures }) => (
        <QuietButton
          key={`${name} ${figures}`}
          onClick={() => {
            window.history.pushState(null, "", `?${new URLSearchParams({ name, figures })}`);
            sceneOpened({ name, figures });
          }}
        >
          {figures === "usual" ? name : `${name}, longest figures`}
        </QuietButton>
      ))}
    </main>
  );
}

const openedAsAddressed = () => {
  const { name, figures } = Object.fromEntries(new URLSearchParams(window.location.search));
  sceneOpened(name === undefined ? null : { name, figures: figures === "longest" ? "longest" : "usual" });
};
openedAsAddressed();
// The browser's Back goes back to the picker.
window.addEventListener("popstate", openedAsAddressed);

/** @public What the try page offers a check, on its window. */
export interface TryPage {
  /** Opens the page on the Scene `named`, or the picker for null, without loading again: nothing is left of what was
   * open, its time included. */
  sceneOpened(named: SceneNamed | null): void;
  /** The phone stops the mic of a page that is recording, as a call or a lock does. */
  micStopped(): void;
  /** Steps the page's time on until nothing that ends still moves; fails if the page never stands still. */
  settled(): Promise<void>;
}

// How far each step goes, in seconds: as far as the feed's glide counts one frame for, so it glides as it would.
const STEP = 0.1;
// The most steps before a page counts as never standing still: 3 seconds, longer than any motion that ends.
const MOST_STEPS = 30;

// Once the browser has drawn the page twice, so it has told the page of each size and scroll that changed, and the page
// has answered.
const drawnTwice = () =>
  new Promise<void>((done) => {
    let frames = 0;
    const stop = realClock.frames(() => {
      frames++;
      if (frames > 2) {
        stop();
        done();
      }
    });
  });

const offered: TryPage = {
  sceneOpened,
  micStopped: () => world?.micStopped(),
  settled: async () => {
    await drawnTwice();
    for (let steps = 0; clock.moving(); steps++) {
      if (steps >= MOST_STEPS) {
        throw new Error(`the page never stands still: after ${MOST_STEPS * STEP} seconds of its time, it still moves`);
      }
      clock.step(STEP);
      await drawnTwice();
    }
  },
};
Object.assign(window, offered);
