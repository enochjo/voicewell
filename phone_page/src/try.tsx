// The try page's front door: the Phone page in the Scripted World, playing the Scene its address names as `scene`; or,
// naming none there is, the Scene picker, every Scene by name, each opening the page on it.
import { createRoot } from "react-dom/client";
import { realClock } from "./clock";
import { PlaceTitle, Row, Rows } from "./parts";
import { SCENES } from "./scenes";
import { scriptedWorld } from "./scripted_world";
import { type SteppedClock, steppedClock } from "./stepped_clock";
import type { Showing } from "./world";
import "./page.css";

export type { Eases, FOR_GOOD } from "./motion";

const named = new URLSearchParams(window.location.search).get("scene");
const scene = SCENES.find((each) => each.name === named);
const clock = steppedClock();
// What the page last showed, as the pure piece says, for a check to tell one place, menu page or pop-up from another.
let showing: Showing | null = null;
// A check steps the page's time itself, having said so before the page loads; on a phone, time keeps up with the
// phone's own, frame by frame, stepping motion on the page's thread, which may judder where the shipped page doesn't.
if (!("timeStepped" in window)) {
  let last: number | null = null;
  realClock.frames((now) => {
    clock.step(now - (last ?? now));
    last = now;
  });
}

// Opens the picker or the page, and gives the clock the page's time moves by.
async function pageOpened(): Promise<SteppedClock> {
  if (scene === undefined) {
    createRoot(document.getElementById("page") as HTMLElement).render(
      <main className="start">
        <PlaceTitle line="Pick one to open the Phone page on it, then keep tapping.">Scenes</PlaceTitle>
        <Rows>
          {SCENES.map(({ name }) => (
            <Row
              key={name}
              label={name}
              end="opens"
              onClick={() => {
                window.location.search = `?${new URLSearchParams({ scene: name })}`;
              }}
            />
          ))}
        </Rows>
      </main>,
    );
  } else {
    // The page draws itself into the picker's place as it loads, so it loads only once a Scene is picked.
    const { openPage } = await import("./page");
    openPage(
      scriptedWorld(scene, clock, (now) => {
        showing = now;
      }),
    );
  }
  return clock;
}

/** What the try page offers a check, on its window: its time, stepped, and what it shows. */
export interface TryPage {
  /** The clock the page's time moves by, once the page has opened. */
  readonly clock: Promise<SteppedClock>;
  /** Steps the page's time on by `seconds`; ends once the page has drawn it and answered what that drawing set off. */
  stepped(seconds: number): Promise<void>;
  /** What the page last showed, as the pure piece says; null before it is drawn. */
  showing(): Showing | null;
}

// Once the page has drawn the next frame, and answered what that drawing set off.
const drawn = () =>
  new Promise<void>((done) => {
    const stop = realClock.frames(() => {
      stop();
      realClock.after(0, done);
    });
  });
const offered: TryPage = {
  clock: pageOpened(),
  stepped: async (seconds) => {
    if (seconds > 0) {
      (await offered.clock).step(seconds);
    }
    await drawn();
  },
  showing: () => showing,
};
Object.assign(window, offered);
