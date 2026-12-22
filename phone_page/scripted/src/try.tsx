// The try page's front door: the Phone page in the Scripted World, open on the Scene its address names as `scene`; or,
// naming none there is, the picker, every Screen by its Scene's name, each opening the page on it without loading again.
import { createRoot } from "react-dom/client";
import { realClock } from "../../page/src/clock";
import { openPage } from "../../page/src/page";
import { PlaceTitle, Row, Rows } from "../../page/src/parts";
import type { Showing } from "../../page/src/world";
import { SCENES } from "./scenes";
import { scriptedWorld } from "./scripted_world";
import { type SteppedClock, steppedClock } from "./stepped_clock";
import "../../page/src/page.css";

export type { Eases, FOR_GOOD } from "../../page/src/motion";

// The clock the page now open moves by, and what that page last showed, as the pure piece says, for a check to tell one
// place, menu page or pop-up from another; and what closes it, or the picker.
let clock: SteppedClock = steppedClock();
let showing: Showing | null = null;
let close = () => {};
// A check steps the page's time itself, having said so before the page loads; on a phone, time keeps up with the
// phone's own, frame by frame, stepping motion on the page's thread, which may judder where the shipped page doesn't.
if (!("timeStepped" in window)) {
  let last: number | null = null;
  realClock.frames((now) => {
    clock.step(now - (last ?? now));
    last = now;
  });
}

// Opens the page on the Scene `named`, or the picker if there is none, in place of whatever was open, as if loaded
// afresh: at its top, its clock at 0.
function sceneOpened(named: string | null): void {
  close();
  window.scrollTo(0, 0);
  clock = steppedClock();
  showing = null;
  const scene = SCENES.find((each) => each.name === named);
  if (scene === undefined) {
    const root = createRoot(document.getElementById("page") as HTMLElement);
    root.render(<Picker />);
    close = () => root.unmount();
  } else {
    close = openPage(
      scriptedWorld(scene, clock, (now) => {
        showing = now;
      }),
    );
  }
}

function Picker() {
  return (
    <main className="start">
      <PlaceTitle line="Pick one to open the Phone page on it, then keep tapping.">Screens</PlaceTitle>
      <Rows>
        {SCENES.map(({ name }) => (
          <Row
            key={name}
            label={name}
            end="opens"
            onClick={() => {
              window.history.pushState(null, "", `?${new URLSearchParams({ scene: name })}`);
              sceneOpened(name);
            }}
          />
        ))}
      </Rows>
    </main>
  );
}

const sceneInAddress = () => new URLSearchParams(window.location.search).get("scene");
const openedAsAddressed = () => sceneOpened(sceneInAddress());
openedAsAddressed();
// The browser's Back goes back to the picker.
window.addEventListener("popstate", openedAsAddressed);

/** @public What the try page offers a check, on its window: its time, stepped, and what it shows. */
export interface TryPage {
  /** The clock the open page's time moves by. */
  clock(): SteppedClock;
  /** Opens the page on the Scene `named`, without loading again: nothing is left of what was open, its time included. */
  sceneOpened(named: string): void;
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
  clock: () => clock,
  sceneOpened,
  stepped: async (seconds, unseen = false) => {
    const onlyMoved = seconds > 0 && clock.step(seconds);
    if (unseen && onlyMoved) {
      return;
    }
    await quiet();
    if (unseen && !frameAnswers()) {
      return;
    }
    // React may answer a drawing after its frame, later on a busy Mac, and that answer needs drawing too.
    do {
      await drawn();
      await quiet();
    } while (frameAnswers());
  },
  showing: () => showing,
};
Object.assign(window, offered);
