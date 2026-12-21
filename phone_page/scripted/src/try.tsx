// The try page's front door: the Phone page in the Scripted World, playing the Scene its address names as `scene`; or,
// naming none there is, the Scene picker, every Scene by name, each opening the page on it.
import { createRoot } from "react-dom/client";
import { realClock } from "../../page/src/clock";
import { PlaceTitle, Row, Rows } from "../../page/src/parts";
import type { Showing } from "../../page/src/world";
import { SCENES } from "./scenes";
import { scriptedWorld } from "./scripted_world";
import { type SteppedClock, steppedClock } from "./stepped_clock";
import "../../page/src/page.css";

export type { Eases, FOR_GOOD } from "../../page/src/motion";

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
    const { openPage } = await import("../../page/src/page");
    openPage(
      scriptedWorld(scene, clock, (now) => {
        showing = now;
      }),
    );
  }
  return clock;
}

/** @public What the try page offers a check, on its window: its time, stepped, and what it shows. */
export interface TryPage {
  /** The clock the page's time moves by, once the page has opened. */
  readonly clock: Promise<SteppedClock>;
  /**
   * Steps the page's time on by `seconds`; ends once the page has drawn it and answered what that drawing set off. If
   * `unseen`, a step that only moved animations of transform and opacity ends at once, its frame left to the next.
   */
  stepped(seconds: number, unseen?: boolean): Promise<void>;
  /** What the page last showed, as the pure piece says; null before it is drawn. */
  showing(): Showing | null;
}

// What a browser's next frame would answer, kept as the page runs: each size a ResizeObserver watches, as last told to
// it, and where the page stood scrolled as last told; a frame tells each that changed.
const toldSizes = new Map<ResizeObserver, Map<Element, string>>();
const sizeOf = (element: Element) => {
  const { width, height, padding, borderWidth, boxSizing } = getComputedStyle(element);
  return `${width} ${height} ${padding} ${borderWidth} ${boxSizing}`;
};
window.ResizeObserver = class extends ResizeObserver {
  constructor(then: ResizeObserverCallback) {
    super((entries, observer) => {
      for (const { target } of entries) {
        sizes.set(target, sizeOf(target));
      }
      then(entries, observer);
    });
    const sizes = new Map<Element, string>();
    toldSizes.set(this, sizes);
  }
  override observe(target: Element, options?: ResizeObserverOptions) {
    toldSizes.get(this)?.set(target, "untold");
    super.observe(target, options);
  }
  override unobserve(target: Element) {
    toldSizes.get(this)?.delete(target);
    super.unobserve(target);
  }
  override disconnect() {
    toldSizes.get(this)?.clear();
    super.disconnect();
  }
};
const scrolledNow = () => `${window.scrollX} ${window.scrollY}`;
let toldScrolled = scrolledNow();
window.addEventListener("scroll", () => {
  toldScrolled = scrolledNow();
});
// Whether the next frame would answer anything: a size watched or the scroll changed since last told.
const frameAnswers = () =>
  scrolledNow() !== toldScrolled ||
  [...toldSizes.values()].some((sizes) => [...sizes].some(([element, size]) => sizeOf(element) !== size));
// Once what the page set off has run: each task it queued has, and those they queued in turn, to a turn changing nothing.
const quiet = async () => {
  let changed = false;
  const changes = new MutationObserver(() => {
    changed = true;
  });
  changes.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  const turn = () =>
    new Promise<void>((done) => {
      const { port1, port2 } = new MessageChannel();
      port1.onmessage = () => done();
      port2.postMessage(null);
    });
  for (let still = 0; still < 2; ) {
    await turn();
    still = changes.takeRecords().length === 0 && !changed ? still + 1 : 0;
    changed = false;
  }
  changes.disconnect();
};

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
  stepped: async (seconds, unseen = false) => {
    const onlyMoved = seconds > 0 && (await offered.clock).step(seconds);
    if (unseen && onlyMoved) {
      return;
    }
    if (unseen) {
      await quiet();
      if (!frameAnswers()) {
        return;
      }
    }
    await drawn();
  },
  showing: () => showing,
};
Object.assign(window, offered);
