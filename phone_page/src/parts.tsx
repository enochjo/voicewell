// The shared parts every place of the Phone page is built from: the main, quiet and danger buttons, the row, the
// pop-up, the place title and calm message, and the text field. They only draw; what they say and
// what a tap does come from the place using them. Their look is parts.css.
import { type InputHTMLAttributes, type ReactNode, useId, useLayoutEffect, useReducer, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { type Clock, useClock } from "./clock";
import { BackIcon, ChosenIcon, FoldIcon, OpensIcon } from "./icons";
import { moved, type Timed, useChanged } from "./motion";
import { MS_PER_SECOND, tokenNumber } from "./token_values";
import "./parts.css";

/**
 * 1. Main button: the one thing to do on a place, filled with the Voicewell colour. With no `onClick` it sends the form
 * it ends.
 */
export function MainButton({ children, onClick }: { readonly children: ReactNode; readonly onClick?: () => void }) {
  return (
    <button type={onClick === undefined ? "submit" : "button"} className="main-button" onClick={onClick}>
      {children}
    </button>
  );
}

/**
 * 2. Quiet button: a second thing to do, the same shape tinted with the Voicewell colour; never bare words. With a null
 * `onClick` it can't be tapped yet, and is grey.
 */
export function QuietButton({
  children,
  onClick,
}: {
  readonly children: ReactNode;
  readonly onClick: (() => void) | null;
}) {
  return (
    <button type="button" className="quiet-button" disabled={onClick === null} onClick={onClick ?? undefined}>
      {children}
    </button>
  );
}

/** 3. Danger button: what can't be undone, such as End for everyone, in red. */
export function DangerButton({ children, onClick }: { readonly children: ReactNode; readonly onClick?: () => void }) {
  return (
    <button type="button" className="danger-button" onClick={onClick}>
      {children}
    </button>
  );
}

/**
 * A list of rows on one surface. Every row in it has an icon or none does. In a pop-up it sits on the pop-up itself,
 * unless it is a `card` of its own, as each Receipt is.
 */
export function Rows({ children, card = false }: { readonly children: ReactNode; readonly card?: boolean }) {
  return <div className={card ? "rows card" : "rows"}>{children}</div>;
}

/**
 * 4. Row: one line of a list, with an optional icon, its words, value and end mark, and its `look`. Tapped, it hands
 * `onClick` itself, for a pop-up to grow from; with no `onClick` it is only shown.
 */
export function Row({
  icon,
  label,
  value,
  end,
  look,
  onClick,
}: {
  readonly icon?: ReactNode;
  readonly label: ReactNode;
  readonly value?: string;
  readonly end?: "opens" | "folded" | "unfolded" | "chosen" | "on" | "off" | undefined;
  readonly look?: "danger" | "total" | undefined;
  readonly onClick?: (row: HTMLElement) => void;
}) {
  const kind = look === undefined ? "" : ` ${look}`;
  const isSwitch = end === "on" || end === "off";
  const inside = (
    <>
      {icon === undefined ? null : <span className="list-row-icon">{icon}</span>}
      <span className="list-row-label">{label}</span>
      {value === undefined ? null : <span className="list-row-value">{value}</span>}
      {end === "opens" ? (
        <span className="list-row-end">
          <OpensIcon />
        </span>
      ) : end === "folded" || end === "unfolded" ? (
        <FoldMark unfolded={end === "unfolded"} />
      ) : end === "chosen" ? (
        <span className="list-row-chosen">
          <ChosenIcon />
        </span>
      ) : isSwitch ? (
        <Switch on={end === "on"} />
      ) : null}
    </>
  );
  if (onClick === undefined) {
    return <div className={`list-row${kind}`}>{inside}</div>;
  }
  return (
    <button
      type="button"
      className={`list-row${kind}`}
      {...(isSwitch ? { role: "switch", "aria-checked": end === "on" } : {})}
      {...(end === "folded" || end === "unfolded" ? { "aria-expanded": end === "unfolded" } : {})}
      onClick={(event) => onClick(event.currentTarget)}
    >
      {inside}
    </button>
  );
}

// How what is tapped turns over or slides across: springily, as a pop-up grows.
const FLIPS: Timed = { lasts: "--motion-grow", waits: [], eases: "springy" };
// How a switch's colour changes as it turns on or off.
const RECOLOURS: Timed = { lasts: "--motion-grow", waits: [], eases: "gently" };

// A row's fold mark, which turns to point up as what it folds opens.
function FoldMark({ unfolded }: { readonly unfolded: boolean }) {
  const mark = useRef<HTMLSpanElement>(null);
  useChanged(mark, ["transform"], FLIPS, [unfolded]);
  return (
    <span className={unfolded ? "list-row-end unfolded" : "list-row-end folded"} ref={mark}>
      <FoldIcon />
    </span>
  );
}

// A row's switch, its knob sliding across and its colour changing as it turns on or off.
function Switch({ on }: { readonly on: boolean }) {
  const colour = useRef<HTMLSpanElement>(null);
  const knob = useRef<HTMLSpanElement>(null);
  useChanged(colour, ["opacity"], RECOLOURS, [on]);
  useChanged(knob, ["transform"], FLIPS, [on]);
  return (
    <span className={on ? "switch on" : "switch off"} aria-hidden="true">
      <span className="switch-on" ref={colour} />
      <span className="switch-knob" ref={knob} />
    </span>
  );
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
// words have gone.
const FROSTS: Timed = { lasts: "--motion-snap", waits: [], eases: "gently" };
const WORDS_SHOW: Timed = { lasts: "--motion-words", waits: [], eases: "gently" };
const SHRINKS: Timed = { lasts: "--motion-snap", waits: ["--motion-words"], eases: "snappy" };

/**
 * 5. Pop-up: the one surface that grows out of what was tapped, `from`, over a still, frosted page, `veiled` unless it
 * sits on another pop-up. Its title row, `title` with Back while `back` is given, is always first, over `children`.
 * It sits where `placed` puts it for the size its content wants. It is modal: only it and `alsoLive` can be reached
 * while it is on top. A tap on the page around it is `left`; once `open` is false it shrinks back into `from` as it is
 * then, and `closed` is told.
 */
export function PopUp({
  from,
  open,
  placed,
  title,
  back,
  veiled,
  alsoLive,
  left,
  closed,
  children,
}: {
  readonly from: HTMLElement;
  readonly open: boolean;
  readonly placed: (wanted: { readonly width: number; readonly height: number }) => Placed;
  readonly title: string;
  readonly back: (() => void) | null;
  readonly veiled: boolean;
  readonly alsoLive: HTMLElement | null;
  readonly left: () => void;
  readonly closed: () => void;
  readonly children: ReactNode;
}) {
  const shape = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const surface = useRef<HTMLDivElement>(null);
  const fromLook = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const veil = useRef<HTMLButtonElement>(null);
  // The latest of what may change while it is open, read as it grows, refits and closes.
  const latest = useRef({ from, placed, closed });
  latest.current = { from, placed, closed };
  const way = useRef<Box | null>(null);
  const [shown, setShown] = useState(false);
  const [words, setWords] = useState(false);
  const [clear, setClear] = useState<Corner | null>(null);
  const titled = useId();
  const clock = useClock();
  useChanged(veil, ["opacity"], FROSTS, [shown]);
  useChanged(inner, ["opacity"], WORDS_SHOW, [words]);

  // Opening: drawn exactly over what was tapped, with its corners, it grows out of it, and what was tapped is hidden,
  // unless it is the menu's button, which stays over it as its ✕. The words come in once it has mostly grown.
  useLayoutEffect(() => {
    const element = shape.current;
    const box = inner.current;
    const wants = content.current;
    const own = surface.current;
    const first = fromLook.current;
    if (element === null || box === null || wants === null || own === null || first === null) {
      return;
    }
    const placedNow = (): Box => {
      const at = latest.current.placed({ width: wants.offsetWidth, height: wants.offsetHeight });
      box.style.width = `${at.width}px`;
      box.style.maxHeight = `${at.scrollsPast}px`;
      setClear(at.clear);
      return at;
    };
    const start = boxOf(from);
    const end = placedNow();
    way.current = end;
    if (from !== alsoLive) {
      from.style.visibility = "hidden";
    }
    const released = modal([
      element,
      ...(veil.current === null ? [] : [veil.current]),
      ...(alsoLive ? [alsoLive] : []),
    ]);
    if (!element.contains(document.activeElement)) {
      element.focus({ preventScroll: true });
    }
    setShown(true);
    void scaledBetween(clock, element, box, end, start, end, GROWS);
    // It first looks like what it grows from, its own look coming in over that as it grows, what it grew from staying
    // under it, so nothing shows through, until it has all but grown.
    cornersAs(first, start, end);
    const allBut = tokenNumber(element, "--motion-grow-all-but");
    void moved(clock, own, [{ opacity: 0 }, { opacity: 1, offset: allBut }, { opacity: 1 }], GROWS);
    void moved(clock, first, [{ opacity: 1 }, { opacity: 1, offset: allBut }, { opacity: 0 }], GROWS);
    const grow = tokenNumber(element, GROWS.lasts);
    const stopWaiting = clock.after((grow / MS_PER_SECOND) * tokenNumber(element, "--motion-grow-words-in"), () =>
      setWords(true),
    );
    // As its content changes, or the keyboard comes or goes, it moves to where it now sits.
    const refit = () => {
      const was = way.current;
      if (was === null) {
        return;
      }
      const now = placedNow();
      const shifted = [now.left - was.left, now.top - was.top, now.width - was.width, now.height - was.height];
      if (shifted.every((by) => Math.abs(by) < 1)) {
        return;
      }
      void scaledBetween(clock, element, box, now, was, now, GROWS);
      way.current = now;
    };
    const resized = new ResizeObserver(refit);
    resized.observe(wants);
    window.visualViewport?.addEventListener("resize", refit);
    return () => {
      stopWaiting();
      resized.disconnect();
      window.visualViewport?.removeEventListener("resize", refit);
      released();
      const home = latest.current.from;
      from.style.visibility = "";
      home.style.visibility = "";
      if (home.isConnected && (document.activeElement === document.body || element.contains(document.activeElement))) {
        home.focus({ preventScroll: true });
      }
    };
  }, []);

  // Closing: the words go first, then it snaps back into what it grew from, measured again in case it moved, or into
  // what it closes into now; with nothing left to close into, it is gone at once.
  useLayoutEffect(() => {
    const element = shape.current;
    const box = inner.current;
    const own = surface.current;
    const first = fromLook.current;
    const was = way.current;
    if (open || element === null || box === null || own === null || first === null || was === null) {
      return;
    }
    way.current = null;
    setWords(false);
    setShown(false);
    const home = latest.current.from;
    if (!home.isConnected) {
      latest.current.closed();
      return;
    }
    const into = boxOf(home);
    void scaledBetween(clock, element, box, was, was, into, SHRINKS).then(() => latest.current.closed());
    // Its own look fades as it shrinks, showing the look of what it shrinks into, drawn under it all along.
    cornersAs(first, into, was);
    first.style.opacity = "1";
    void moved(clock, own, drawnAsLast(own, [{ opacity: 1 }, { opacity: 0 }]), SHRINKS);
  }, [open]);

  return createPortal(
    <>
      {veiled ? (
        <button
          type="button"
          aria-label="Close"
          className={shown ? "pop-up-veil open" : "pop-up-veil"}
          ref={veil}
          onClick={left}
        />
      ) : null}
      <div
        className="pop-up"
        ref={shape}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titled}
        tabIndex={-1}
        data-clear={clear ?? undefined}
      >
        <div className="pop-up-from" ref={fromLook} />
        <div className="pop-up-surface" ref={surface}>
          <div className={words ? "pop-up-inner" : "pop-up-inner hidden"} ref={inner}>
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
    </>,
    document.body,
  );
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
 * Where a pop-up grown from `from` sits on the page: across the middle of the screen, as high as `from` is, inside
 * what the screen shows, which the keyboard shrinks, clear of its safe areas, and no taller.
 */
export function overThePage(
  from: HTMLElement,
): (wanted: { readonly width: number; readonly height: number }) => Placed {
  return ({ width, height }) => {
    const margin = tokenNumber(from, "--margin");
    const shownTop = (window.visualViewport?.offsetTop ?? 0) + tokenNumber(from, "--safe-top") + margin;
    const shownBottom =
      (window.visualViewport?.offsetTop ?? 0) +
      tokenNumber(from, "--visible-height") -
      tokenNumber(from, "--safe-area-bottom") -
      margin;
    const tall = Math.min(height, shownBottom - shownTop);
    const top = Math.max(shownTop, Math.min(boxOf(from).top, shownBottom - tall));
    return {
      left: (document.documentElement.clientWidth - width) / 2,
      top,
      width,
      height: tall,
      scrollsPast: tall,
      clear: null,
    };
  };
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

// Where an element is on screen.
interface Box {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

// Each corner's radius, from the top left on round.
const CORNERS = [
  "borderTopLeftRadius",
  "borderTopRightRadius",
  "borderBottomRightRadius",
  "borderBottomLeftRadius",
] as const;

// Where `element` is on screen, and its corners there, in CSS pixels as CORNERS lists them: a row's are its list's, at
// the list's ends.
function boxOf(element: HTMLElement): Box & { readonly corners: readonly number[] } {
  const { left, top, width, height } = element.getBoundingClientRect();
  const list = element.parentElement?.classList.contains("rows") ? element.parentElement : null;
  const style = getComputedStyle(element);
  let corners = CORNERS.map((corner) => Number.parseFloat(style[corner]) || 0);
  if (list !== null) {
    const round = Number.parseFloat(getComputedStyle(list).borderTopLeftRadius) || 0;
    const top = element === list.firstElementChild ? round : 0;
    const bottom = element === list.lastElementChild ? round : 0;
    corners = [top, top, bottom, bottom];
  }
  return { left, top, width, height, corners };
}

// Gives `look`, the look of what a pop-up laid out at `at` grows from or shrinks into, the corners `shape` shows, as
// they show once the pop-up is scaled to stand over it.
function cornersAs(look: HTMLElement, shape: Box & { readonly corners: readonly number[] }, at: Box): void {
  CORNERS.forEach((corner, each) => {
    const radius = shape.corners[each] ?? 0;
    look.style[corner] = `${(radius * at.width) / shape.width}px ${(radius * at.height) / shape.height}px`;
  });
}

// How many steps the inside of a pop-up is scaled back in as its shape scales, so its words keep their size; guessed.
const COUNTER_STEPS = 12;

/**
 * Moves `shape`, laid out at `at`, from showing over `from` to showing over `to`, as `timed` says, by scaling it, its
 * `inside` scaled back as far so what it holds keeps its size; each is drawn as it ends once it has moved.
 */
function scaledBetween(
  clock: Clock,
  shape: HTMLElement,
  inside: HTMLElement,
  at: Box,
  from: Box,
  to: Box,
  timed: Timed,
): Promise<void> {
  Object.assign(shape.style, {
    left: `${at.left}px`,
    top: `${at.top}px`,
    width: `${at.width}px`,
    height: `${at.height}px`,
  });
  const across = (box: Box) => box.width / at.width;
  const down = (box: Box) => box.height / at.height;
  const counter = Array.from({ length: COUNTER_STEPS + 1 }, (_, step) => {
    const through = step / COUNTER_STEPS;
    const x = across(from) + (across(to) - across(from)) * through;
    const y = down(from) + (down(to) - down(from)) * through;
    return { transform: `scale(${1 / x}, ${1 / y})`, offset: through };
  });
  void moved(clock, inside, drawnAsLast(inside, counter), timed);
  const over = (box: Box) =>
    `translate(${box.left - at.left}px, ${box.top - at.top}px) scale(${across(box)}, ${down(box)})`;
  return moved(clock, shape, drawnAsLast(shape, [{ transform: over(from) }, { transform: over(to) }]), timed);
}

// `keyframes`, having drawn `element` as the last of them, so it shows so once it has moved, as the motion module asks.
function drawnAsLast(element: HTMLElement, keyframes: Keyframe[]): Keyframe[] {
  const { offset: _, ...last } = keyframes.at(-1) ?? {};
  Object.assign(element.style, last);
  return keyframes;
}

/** 6. Place title: one size, at the top of a place, with the `line` that goes with it, if any, close under it. */
export function PlaceTitle({ children, line }: { readonly children: ReactNode; readonly line?: ReactNode }) {
  return (
    <header className="place-head">
      <h1 className="place-title">{children}</h1>
      {line === undefined || line === null ? null : <p className="calm">{line}</p>}
    </header>
  );
}

/** 6. Calm message: what happened and what to do, in a calm sentence, on the place it is about. */
export function Calm({ children }: { readonly children: ReactNode }) {
  return <p className="calm">{children}</p>;
}

/** 7. Text field: a control like the buttons, its purpose said inside it, as `placeholder`, with no label above. */
export function TextField({
  placeholder,
  ...more
}: { readonly placeholder: string } & Omit<InputHTMLAttributes<HTMLInputElement>, "className" | "style">) {
  return (
    <input
      className="text-field"
      aria-label={placeholder}
      placeholder={placeholder}
      autoComplete="off"
      enterKeyHint="done"
      {...more}
    />
  );
}
