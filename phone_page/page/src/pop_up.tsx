// The pop-up: the one modal surface, growing out of what was tapped, keeping to what the screen shows as its content or
// the keyboard changes, and closing back, solid, into what it grew from. What it holds comes from the place using it. Its
// look is parts.css.
import {
  createContext,
  type ReactNode,
  type RefObject,
  useContext,
  useId,
  useLayoutEffect,
  useReducer,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { type Clock, useClock } from "./clock";
import { BackIcon } from "./icons";
import { firstArrives, moved, movedAlong, type Timed, useChanged } from "./motion";
import { tokenNumber } from "./token_values";
import "./parts.css";

/** What an element is given so that a pop-up grows from it by `name`; no two elements shown at once share a name. */
export function grownFrom(name: string | undefined): { readonly "data-grown-from"?: string } {
  return name === undefined ? {} : { "data-grown-from": name };
}

// The element shown that a pop-up grows from by `name`, as it is drawn now; null where none is.
function named(name: string): HTMLElement | null {
  return document.querySelector(`[data-grown-from="${CSS.escape(name)}"]`);
}

const FirstDraw = createContext<{ readonly current: boolean }>({ current: false });

/**
 * Gives every pop-up inside whether this is the page's first draw: a pop-up open by then
 * stands open and still, as if it had grown before.
 */
export function FirstDrawGiven({ children }: { readonly children: ReactNode }) {
  const firstDraw = useRef(true);
  useLayoutEffect(() => {
    firstDraw.current = false;
  }, []);
  return <FirstDraw.Provider value={firstDraw}>{children}</FirstDraw.Provider>;
}

/**
 * Where a pop-up sits once grown, in CSS pixels on screen; how tall its title and content may be, scrolling past that,
 * from its top; and the corner of it kept clear for the menu's button.
 */
export interface Placed {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
  readonly scrollsPast: number;
  readonly clear: Corner | null;
}

/** A corner of a pop-up. */
export type Corner = "top-left" | "top-right" | "bottom-left" | "bottom-right";

// How a pop-up grows, and moves as its content changes: springily.
const GROWS: Timed = { lasts: "--motion-grow", waits: [], eases: "springy" };

// How the page behind a pop-up frosts and clears, and its words come in and go; and how it shrinks back, once its
// words have gone, its shadow fading on the way.
const FROSTS: Timed = { lasts: "--motion-snap", waits: [], eases: "gently" };
const WORDS_SHOW: Timed = { lasts: "--motion-words", waits: [], eases: "gently" };
const SHRINKS: Timed = { lasts: "--motion-snap", waits: ["--motion-words"], eases: "snappy" };
const SHADOW_GOES: Timed = { ...SHRINKS, eases: "gently" };

/** What one layer of a pop-up shows: its title over its content. */
export interface Shown {
  readonly title: string;
  readonly children: ReactNode;
}

/** A page of a pop-up, named by its `key`, which grows from its row, named `from`, over the pop-up, and goes `back`. */
export interface PopUpPage extends Shown {
  readonly key: string;
  readonly from: string;
  readonly back: () => void;
}

/**
 * 5. Pop-up: the one modal surface, grown from `from` on the frosted page, and shrunk back once not `open`, then `closed`;
 * a tap around all but `alsoLive` is `left`. Its `page`, if any, lies over it, covering it whole wherever it is `placed`.
 */
export function PopUp({
  from,
  open,
  placed,
  title,
  page,
  alsoLive,
  left,
  closed,
  children,
}: Shown & {
  readonly from: string;
  readonly open: boolean;
  readonly placed: Placing;
  readonly page: PopUpPage | null;
  readonly alsoLive: string | null;
  readonly left: () => void;
  readonly closed: () => void;
}) {
  const veil = useRef<HTMLButtonElement>(null);
  const first = useRef<LayerDrawn>(null);
  const firstDraw = useContext(FirstDraw);
  const [frosted, setFrosted] = useState(() => firstDraw.current);
  useLayoutEffect(() => setFrosted(true), []);
  useChanged(veil, ["opacity"], FROSTS, [frosted && open]);
  const [pageShown, pageGone, times] = useKept(open ? page : null);
  const pageDrawn = pageShown === null ? null : `${pageShown.key} ${times}`;
  // The page last fully grown, which covers what is under it until it goes back into it.
  const [grown, setGrown] = useState(() => (firstDraw.current ? pageDrawn : null));
  const covered = pageDrawn !== null && grown === pageDrawn && (page !== null || !open);
  const both = { placed, alsoLive };
  return createPortal(
    <>
      <button
        type="button"
        aria-label="Close"
        className={frosted && open ? "pop-up-veil open" : "pop-up-veil"}
        ref={veil}
        onClick={left}
      />
      <Layer
        {...both}
        from={from}
        open={open}
        title={title}
        back={null}
        around={veil}
        drawn={first}
        under={null}
        covered={covered}
        grown={null}
        closed={closed}
      >
        {children}
      </Layer>
      {pageShown === null ? null : (
        <Layer
          key={pageDrawn}
          {...both}
          // Back shrinks it into its row; closing the whole pop-up, into what that grew from.
          from={open ? pageShown.from : from}
          open={open && page !== null}
          title={pageShown.title}
          back={pageShown.back}
          around={null}
          drawn={null}
          under={first}
          covered={false}
          grown={() => setGrown(pageDrawn)}
          closed={pageGone}
        >
          {pageShown.children}
        </Layer>
      )}
    </>,
    document.body,
  );
}

// Where a pop-up whose content is as big as `wanted` sits, grown from what is at `from`.
type Placing = (wanted: { readonly width: number; readonly height: number }, from: Box) => Placed;

// A layer of a pop-up as drawn: its surface and content; how tall it was last laid out for; and `refit`, which puts it
// at once where it now sits.
interface LayerDrawn {
  readonly surface: HTMLElement;
  readonly content: HTMLElement;
  readonly tall: () => number;
  readonly refit: () => void;
}

// One layer of a pop-up, grown from `from`, or over the layer `under`, at least as tall, and back into it if `from` has
// gone. `covered`, it is hidden and moves at once, unseen; `grown` is told once it is full size.
function Layer({
  from,
  open,
  placed,
  title,
  back,
  around,
  alsoLive,
  drawn,
  under,
  covered,
  grown,
  closed,
  children,
}: Shown & {
  readonly from: string;
  readonly open: boolean;
  readonly placed: Placing;
  readonly back: (() => void) | null;
  readonly around: RefObject<HTMLElement | null> | null;
  readonly alsoLive: string | null;
  readonly drawn: RefObject<LayerDrawn | null> | null;
  readonly under: RefObject<LayerDrawn | null> | null;
  readonly covered: boolean;
  readonly grown: (() => void) | null;
  readonly closed: () => void;
}) {
  const shape = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const surface = useRef<HTMLDivElement>(null);
  const fromLook = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const shadow = useRef<HTMLDivElement>(null);
  const solid = useRef<HTMLDivElement>(null);
  const arriving = useRef<HTMLDivElement>(null);
  // The latest of what may change while it is open, read as it grows, refits and closes.
  const latest = useRef({ from, placed, covered, grown, closed });
  latest.current = { from, placed, covered, grown, closed };
  const way = useRef<Box | null>(null);
  const firstDraw = useContext(FirstDraw);
  const [words, setWords] = useState(() => firstDraw.current);
  const titled = useId();
  const clock = useClock();
  useChanged(inner, ["opacity"], WORDS_SHOW, [words]);
  useChanged(surface, ["opacity"], WORDS_SHOW, [covered]);

  // Opening: drawn exactly over what was tapped, with its corners, it grows out of it, and what was tapped is hidden,
  // unless it is the menu's button, its ✕. Its words come in once it is full size, so its edge cuts none off.
  useLayoutEffect(() => {
    const element = shape.current;
    const box = inner.current;
    const wants = content.current;
    const own = surface.current;
    const first = fromLook.current;
    if (element === null || box === null || wants === null || own === null || first === null) {
      return;
    }
    const grows = !firstDraw.current;
    const tapped = named(from);
    const live = alsoLive === null ? null : named(alsoLive);
    if (!grows) {
      // Whoever tapped it had it on the screen.
      tapped?.scrollIntoView({ block: "nearest" });
    }
    // Where what it grows from was last seen, for one gone since.
    let start = boxOf(tapped);
    let tall = 0;
    const placedNow = (): Box => {
      const home = named(latest.current.from);
      start = home === null ? start : boxOf(home);
      const placedFor = (height: number) => {
        tall = Math.max(height, under?.current?.tall() ?? 0);
        return latest.current.placed({ width: wants.offsetWidth, height: tall }, start);
      };
      let at = placedFor(wants.offsetHeight);
      // Too tall to show whole, it ends after a whole row, field or button.
      const ends = wants.offsetHeight > at.scrollsPast ? lastWholeWithin(wants, at.scrollsPast) : null;
      at = ends === null ? at : placedFor(ends);
      box.style.width = `${at.width}px`;
      box.style.maxHeight = `${Math.min(at.scrollsPast, ends ?? at.scrollsPast)}px`;
      if (at.clear !== null) {
        element.dataset.clear = at.clear;
      }
      endShown(box);
      return at;
    };
    let end = placedNow();
    if (!grows) {
      // Its title may have wrapped to leave the menu's button its room, which one that grows refits to on the way.
      const again = placedNow();
      end = moves(end, again) ? again : end;
    }
    way.current = end;
    if (tapped !== null && from !== alsoLive) {
      tapped.style.visibility = "hidden";
    }
    const released = modal([element, ...(around?.current ? [around.current] : []), ...(live === null ? [] : [live])]);
    if (!element.contains(document.activeElement)) {
      element.focus({ preventScroll: true });
    }
    let stopWaiting: (() => void) | null = null;
    if (grows) {
      void scaledBetween(clock, element, box, end, start, end, GROWS).then(() => {
        if (way.current !== null) {
          latest.current.grown?.();
        }
      });
      // It first looks like what it grows from, its own look coming in over that as it grows, what it grew from staying
      // under it, so nothing shows through, until it has all but grown.
      cornersAs(first, start, end);
      const allBut = tokenNumber(element, "--motion-grow-all-but");
      void moved(clock, own, [{ opacity: 0 }, { opacity: 1, offset: allBut }, { opacity: 1 }], GROWS);
      void moved(clock, first, [{ opacity: 1 }, { opacity: 1, offset: allBut }, { opacity: 0 }], GROWS);
      stopWaiting = clock.after(firstArrives(element, GROWS), () => setWords(true));
    } else {
      void scaledBetween(clock, element, box, end, end, end, null);
    }
    // As its content changes, or what it must cover, or the keyboard comes or goes, it moves to where it now sits, at
    // once while covered.
    const refit = (atOnce: boolean) => {
      const was = way.current;
      if (was === null) {
        return;
      }
      const now = placedNow();
      if (!moves(was, now)) {
        return;
      }
      void scaledBetween(clock, element, box, now, was, now, atOnce || latest.current.covered ? null : GROWS);
      way.current = now;
    };
    if (drawn !== null) {
      drawn.current = { surface: own, content: wants, tall: () => tall, refit: () => refit(true) };
    }
    const resized = new ResizeObserver(() => refit(false));
    resized.observe(wants);
    if (under?.current) {
      resized.observe(under.current.content);
    }
    const shownAnew = () => refit(false);
    window.visualViewport?.addEventListener("resize", shownAnew);
    return () => {
      stopWaiting?.();
      resized.disconnect();
      window.visualViewport?.removeEventListener("resize", shownAnew);
      released();
      if (tapped !== null) {
        tapped.style.visibility = "";
      }
      const home = named(latest.current.from);
      if (home !== null && (document.activeElement === document.body || element.contains(document.activeElement))) {
        home.focus({ preventScroll: true });
      }
    };
  }, []);

  // Closing: its words turn into what it grew from, where that is now, then it snaps back into it, or into what it
  // closes into now, solid and its corners true all the way; with nothing left to close into, it is gone at once.
  const into = useRef<Cornered | null>(null);
  useLayoutEffect(() => {
    const element = shape.current;
    const box = inner.current;
    const own = surface.current;
    const was = way.current;
    const [shadowLayer, solidLayer, arrivingLayer] = [shadow.current, solid.current, arriving.current];
    if (
      element === null ||
      box === null ||
      own === null ||
      was === null ||
      shadowLayer === null ||
      solidLayer === null ||
      arrivingLayer === null
    ) {
      return;
    }
    way.current = null;
    setWords(false);
    // What is under it may have changed as it closed, and is where it now sits before being closed into.
    under?.current?.refit();
    const closesInto = named(latest.current.from) ?? under?.current?.surface ?? null;
    if (closesInto === null) {
      latest.current.closed();
      return;
    }
    const end = boxOf(closesInto);
    into.current = end;
    void scaledBetween(clock, element, box, was, was, end, SHRINKS).then(() => latest.current.closed());
    const { corners } = boxOf(own);
    for (const layer of [shadowLayer, solidLayer]) {
      solidBetween(clock, layer, { ...was, corners }, end, SHRINKS);
    }
    void moved(clock, shadowLayer, drawnAsLast(shadowLayer, [{ opacity: 1 }, { opacity: 0 }]), SHADOW_GOES);
    void moved(clock, arrivingLayer, drawnAsLast(arrivingLayer, [{ opacity: 0 }, { opacity: 1 }]), WORDS_SHOW);
  }, [open]);

  // What it shrinks into is drawn over it as it is now, as its words may change on the way; the menu's button, kept over
  // every pop-up, shows itself.
  useLayoutEffect(() => {
    const home = named(from) ?? under?.current?.surface ?? null;
    if (into.current !== null && home !== null && from !== alsoLive) {
      arriving.current?.replaceChildren(pictureOf(home, into.current));
    }
  });

  return (
    <>
      {open ? null : (
        <div className="pop-up-closing" inert>
          <div className="pop-up-shadow" ref={shadow} />
          <div className="pop-up-solid" ref={solid} />
          <div className="pop-up-home" ref={arriving} />
        </div>
      )}
      <div
        className="pop-up"
        ref={shape}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titled}
        tabIndex={-1}
        data-closing={open ? undefined : ""}
      >
        <div className="pop-up-from" ref={fromLook} />
        <div className={covered ? "pop-up-surface covered" : "pop-up-surface"} ref={surface}>
          <div
            className={words ? "pop-up-inner" : "pop-up-inner hidden"}
            ref={inner}
            onScroll={(event) => endShown(event.currentTarget)}
          >
            <div className="pop-up-content" ref={content}>
              <div className="pop-up-title-row">
                {back === null ? null : (
                  <button type="button" className="pop-up-back" aria-label="Back" onClick={back}>
                    <BackIcon />
                  </button>
                )}
                <h2 className="pop-up-title" id={titled}>
                  {title}
                </h2>
              </div>
              <div className="pop-up-body">{children}</div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

// How far down `content`, a pop-up's, to end it within `most` CSS pixels: after its last row, field or button whole there, a
// pixel short, so none of the next shows as the pop-up scales; else above a line of words cut there; null for neither.
function lastWholeWithin(content: HTMLElement, most: number): number | null {
  const { top, height } = content.getBoundingClientRect();
  const scale = height / content.offsetHeight || 1;
  const down = (at: number) => (at - top) / scale;
  const ends = [...content.querySelectorAll(".list-row, .text-field, .pop-up-body button")].map((row) =>
    down(row.getBoundingClientRect().bottom),
  );
  const last = ends.filter((end) => end <= most).at(-1);
  if (last !== undefined) {
    return last - 1;
  }
  const words = document.createRange();
  const lines = [...content.querySelectorAll(".pop-up-body .calm")].flatMap((said) => {
    words.selectNodeContents(said);
    return [...words.getClientRects()].map((line) => ({ top: down(line.top), bottom: down(line.bottom) }));
  });
  return lines.find((line) => line.top < most && line.bottom > most)?.top ?? null;
}

// Marks whether `scrolls`, what scrolls in a pop-up, has more below, which its look fades into.
function endShown(scrolls: HTMLElement): void {
  scrolls.dataset.more = String(scrolls.scrollHeight - scrolls.clientHeight - scrolls.scrollTop > 1);
}

/**
 * `shown`, and once it is null, the last one it was, until the function returned with it is called, as when what
 * shows it has finished closing; and how many times it has been shown afresh, so one shown again while closing is new.
 */
export function useKept<Shown>(shown: Shown | null): readonly [Shown | null, () => void, number] {
  const [, redrawn] = useReducer((times: number) => times + 1, 0);
  const kept = useRef<Shown | null>(null);
  const times = useRef(0);
  const now = useRef<Shown | null>(null);
  if (shown !== null && now.current === null) {
    times.current += 1;
  }
  now.current = shown;
  if (shown !== null) {
    kept.current = shown;
  }
  return [
    kept.current,
    () => {
      if (now.current === null) {
        kept.current = null;
        redrawn();
      }
    },
    times.current,
  ];
}

/**
 * Where a pop-up `wanted` so big, grown from what is at `from`, sits on the page: across the middle of the screen, as
 * high as `from` is, inside what the screen shows, which the keyboard shrinks, clear of its safe areas, and no taller.
 */
export function overThePage({ width, height }: { readonly width: number; readonly height: number }, from: Box): Placed {
  const page = document.documentElement;
  const margin = tokenNumber(page, "--margin");
  const shownTop = (window.visualViewport?.offsetTop ?? 0) + tokenNumber(page, "--safe-top") + margin;
  const shownBottom =
    (window.visualViewport?.offsetTop ?? 0) +
    tokenNumber(page, "--visible-height") -
    tokenNumber(page, "--safe-area-bottom") -
    margin;
  const tall = Math.min(height, shownBottom - shownTop);
  const top = Math.max(shownTop, Math.min(from.top, shownBottom - tall));
  return { left: (page.clientWidth - width) / 2, top, width, height: tall, scrollsPast: tall, clear: null };
}

// Each pop-up shown now, as what it keeps reachable, the last on top; and what was made inert for the one on top.
const modals: (readonly Element[])[] = [];
const madeInert = new Set<HTMLElement>();

/**
 * Makes everything on the page but `live` inert, so no tap, key or VoiceOver reaches past the pop-up on top, and holds
 * the page still; the one under it, if any, takes over once what this returns is called.
 */
function modal(live: readonly Element[]): () => void {
  modals.push(live);
  reachOnly(live);
  return () => {
    modals.splice(modals.indexOf(live), 1);
    reachOnly(modals.at(-1) ?? null);
  };
}

function reachOnly(live: readonly Element[] | null): void {
  for (const element of madeInert) {
    element.inert = false;
  }
  madeInert.clear();
  document.documentElement.classList.toggle("held", live !== null);
  for (const element of live ?? []) {
    for (let at = element; at.parentElement !== null && at !== document.body; at = at.parentElement) {
      for (const beside of at.parentElement.children) {
        if (beside instanceof HTMLElement && !beside.inert && !live?.some((one) => beside.contains(one))) {
          beside.inert = true;
          madeInert.add(beside);
        }
      }
    }
  }
}

/** Where an element is on screen. */
interface Box {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

// Where an element is on screen, and the radius of each of its corners, from the top left on round.
interface Cornered extends Box {
  readonly corners: readonly number[];
}

// Whether going from `was` to `now` moves any edge as much as a pixel.
function moves(was: Box, now: Box): boolean {
  const shifted = [now.left - was.left, now.top - was.top, now.width - was.width, now.height - was.height];
  return shifted.some((by) => Math.abs(by) >= 1);
}

// Each corner's radius, from the top left on round.
const CORNERS = [
  "borderTopLeftRadius",
  "borderTopRightRadius",
  "borderBottomRightRadius",
  "borderBottomLeftRadius",
] as const;

// Where `element` is on screen, and its corners there, in CSS pixels as CORNERS lists them: a row's are its list's, at
// the list's ends. Nothing is at the screen's top left, no size.
function boxOf(element: HTMLElement | null): Cornered {
  if (element === null) {
    return { left: 0, top: 0, width: 0, height: 0, corners: CORNERS.map(() => 0) };
  }
  const { left, top, width, height } = element.getBoundingClientRect();
  const list = element.parentElement?.classList.contains("rows") ? element.parentElement : null;
  const style = getComputedStyle(element);
  // As round as its size lets it be.
  let corners = CORNERS.map((corner) => Math.min(Number.parseFloat(style[corner]) || 0, width / 2, height / 2));
  if (list !== null) {
    const round = Number.parseFloat(getComputedStyle(list).borderTopLeftRadius) || 0;
    const top = element === list.firstElementChild ? round : 0;
    const bottom = element === list.lastElementChild ? round : 0;
    corners = [top, top, bottom, bottom];
  }
  return { left, top, width, height, corners };
}

// Gives `look`, the look of what a pop-up laid out at `at` grows from, the corners `shape` shows, as they
// show once the pop-up is scaled to stand over it.
function cornersAs(look: HTMLElement, shape: Cornered, at: Box): void {
  CORNERS.forEach((corner, each) => {
    const radius = shape.corners[each] ?? 0;
    look.style[corner] = `${(radius * at.width) / shape.width}px ${(radius * at.height) / shape.height}px`;
  });
}

/**
 * Moves `shape`, laid out at `at`, from showing over `from` to showing over `to`, as `timed` says, or at once if null, by
 * scaling it, its `inside` scaled back as far so what it holds keeps its size; each is drawn as it ends once it has moved.
 */
function scaledBetween(
  clock: Clock,
  shape: HTMLElement,
  inside: HTMLElement,
  at: Box,
  from: Box,
  to: Box,
  timed: Timed | null,
): Promise<void> {
  laidOutAt(shape, at);
  const boxAt = (through: number): Box => {
    const between = (side: keyof Box) => from[side] + (to[side] - from[side]) * through;
    return { left: between("left"), top: between("top"), width: between("width"), height: between("height") };
  };
  const shapeAt = (through: number) => ({ transform: over(boxAt(through), at) });
  const insideAt = (through: number) => {
    const { width, height } = boxAt(through);
    return { transform: `scale(${at.width / width}, ${at.height / height})` };
  };
  Object.assign(shape.style, shapeAt(1));
  Object.assign(inside.style, insideAt(1));
  if (timed === null) {
    return Promise.resolve();
  }
  void movedAlong(clock, inside, insideAt, timed);
  return movedAlong(clock, shape, shapeAt, timed);
}

// Lays `element` out at `at`, measured from its layer's or the screen's top left.
function laidOutAt(element: HTMLElement, at: Box): void {
  Object.assign(element.style, {
    left: `${at.left}px`,
    top: `${at.top}px`,
    width: `${at.width}px`,
    height: `${at.height}px`,
  });
}

// The transform that shows what is laid out at `at` over `box`, scaled from its top left.
function over(box: Box, at: Box): string {
  const [across, down] = [box.width / at.width, box.height / at.height];
  return `translate(${box.left - at.left}px, ${box.top - at.top}px) scale(${across}, ${down})`;
}

// Fills `layer` with a solid shape moving from over `from` to over `to`, as `timed` says, drawn in parts, each scaled
// alone, as scaling it whole would stretch its corners. The two at its top are alike, and the two at its foot.
function solidBetween(clock: Clock, layer: HTMLElement, from: Cornered, to: Cornered, timed: Timed): void {
  const ends = solidParts(to);
  layer.replaceChildren();
  solidParts(from).forEach((at, each) => {
    const part = document.createElement("div");
    part.className = at.disc ? "disc" : "bar";
    laidOutAt(part, at);
    layer.append(part);
    void moved(
      clock,
      part,
      drawnAsLast(part, [{ transform: over(at, at) }, { transform: over(ends[each] ?? at, at) }]),
      timed,
    );
  });
}

// A disc at each corner of a solid shape, then three bars between them: none of its corners is left out, and none shows past its edge.
function solidParts({ left, top, width, height, corners }: Cornered): (Box & { readonly disc: boolean })[] {
  const [topLeft = 0, topRight = 0, bottomRight = 0, bottomLeft = 0] = corners;
  const [right, bottom] = [left + width, top + height];
  const between = (disc: boolean, left: number, top: number, right: number, bottom: number) => ({
    disc,
    left,
    top,
    width: right - left,
    height: bottom - top,
  });
  return [
    between(true, left, top, left + 2 * topLeft, top + 2 * topLeft),
    between(true, right - 2 * topRight, top, right, top + 2 * topRight),
    between(true, right - 2 * bottomRight, bottom - 2 * bottomRight, right, bottom),
    between(true, left, bottom - 2 * bottomLeft, left + 2 * bottomLeft, bottom),
    between(false, left, top + topLeft, right, bottom - bottomLeft),
    between(false, left + topLeft, top, right - topRight, bottom - bottomLeft),
    between(false, left + bottomLeft, top + topLeft, right - bottomRight, bottom),
  ];
}

// A picture of `element` as it is drawn now, standing at `at`: a copy holding every style as worked out, so it looks the
// same wherever it is put, on the colour that shows behind it, whole however far it has faded in.
function pictureOf(element: HTMLElement, at: Cornered): HTMLElement {
  const picture = copyOf(element);
  const own = getComputedStyle(element).backgroundColor;
  let behind: Element = element;
  while (SHOWS_THROUGH.test(getComputedStyle(behind).backgroundColor) && behind.parentElement !== null) {
    behind = behind.parentElement;
  }
  laidOutAt(picture, at);
  Object.assign(picture.style, {
    position: "absolute",
    margin: "0",
    opacity: "1",
    // It casts its own shadow where it stands.
    boxShadow: "none",
    overflow: "hidden",
    borderRadius: at.corners.map((corner) => `${corner}px`).join(" "),
    background: `linear-gradient(${own}, ${own}) ${getComputedStyle(behind).backgroundColor}`,
  });
  return picture;
}
// A colour that shows what is behind it, as a browser gives one worked out.
const SHOWS_THROUGH = /^rgba\(/;

// A copy of `element` and all in it, each part styled as worked out, with no class or name of its own; what is drawn
// before its content, as a row's hairline, is copied as a part.
function copyOf(element: HTMLElement): HTMLElement {
  const copy = document.createElement(element.tagName === "BUTTON" ? "div" : element.tagName);
  copy.style.cssText = `${stylesOf(getComputedStyle(element))} visibility: visible;`;
  const before = getComputedStyle(element, "::before");
  if (before.content !== "none" && before.content !== "normal") {
    const drawn = document.createElement("span");
    drawn.style.cssText = `${stylesOf(before)} visibility: visible;`;
    copy.append(drawn);
  }
  for (const child of element.childNodes) {
    if (child instanceof HTMLElement) {
      copy.append(copyOf(child));
    } else {
      const drawn = child.cloneNode(true);
      if (child instanceof SVGElement && drawn instanceof SVGElement) {
        drawn.style.cssText = `${stylesOf(getComputedStyle(child))} visibility: visible;`;
      }
      copy.append(drawn);
    }
  }
  return copy;
}
const stylesOf = (style: CSSStyleDeclaration) =>
  Array.from(style, (property) => `${property}: ${style.getPropertyValue(property)};`).join(" ");

// `keyframes`, having drawn `element` as the last of them, so it shows so once it has moved, as the motion module asks.
function drawnAsLast(element: HTMLElement, keyframes: Keyframe[]): Keyframe[] {
  const { offset: _, ...last } = keyframes.at(-1) ?? {};
  Object.assign(element.style, last);
  return keyframes;
}
