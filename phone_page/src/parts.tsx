// The shared parts every place of the Phone page is built from: the main, quiet and danger buttons, the row, the
// pop-up, the place title and calm message, and the text field. They only draw; what they say and
// what a tap does come from the place using them. Their look is parts.css.
import { type InputHTMLAttributes, type ReactNode, useId, useLayoutEffect, useReducer, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { BackIcon, ChosenIcon, FoldIcon, OpensIcon } from "./icons";
import { tokenNumber } from "./token_values";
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
        <span className={`list-row-end ${end}`}>
          <FoldIcon />
        </span>
      ) : end === "chosen" ? (
        <span className="list-row-chosen">
          <ChosenIcon />
        </span>
      ) : isSwitch ? (
        <span className={`switch ${end}`} aria-hidden="true" />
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

// How far through its growing a pop-up's words come in, once it has mostly grown.
const WORDS_COME_IN = 0.4;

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

  // Opening: drawn exactly over what was tapped, with its corners, it grows out of it, and what was tapped is hidden,
  // unless it is the menu's button, which stays over it as its ✕. The words come in once it has mostly grown.
  useLayoutEffect(() => {
    const element = shape.current;
    const box = inner.current;
    const wants = content.current;
    if (element === null || box === null || wants === null) {
      return;
    }
    const placedNow = (): Box => {
      const at = latest.current.placed({ width: wants.offsetWidth, height: wants.offsetHeight });
      box.style.width = `${at.width}px`;
      box.style.maxHeight = `${at.scrollsPast}px`;
      setClear(at.clear);
      return { ...at, corners: token(from, "--container-r") };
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
    const grow = tokenNumber(from, "--motion-grow");
    element.animate([frame(start, token(from, "--lifted")), frame(end, token(from, "--raised"))], {
      duration: grow,
      easing: token(from, "--spring"),
      fill: "forwards",
    });
    const later = setTimeout(() => setWords(true), grow * WORDS_COME_IN);
    // As its content changes, or the keyboard comes or goes, it moves to where it now sits.
    const refit = () => {
      const was = way.current;
      if (was === null) {
        return;
      }
      const now = placedNow();
      const moved = [now.left - was.left, now.top - was.top, now.width - was.width, now.height - was.height];
      if (moved.every((by) => Math.abs(by) < 1)) {
        return;
      }
      element.animate([frame(was, token(from, "--raised")), frame(now, token(from, "--raised"))], {
        duration: grow,
        easing: token(from, "--spring"),
        fill: "forwards",
      });
      way.current = now;
    };
    const resized = new ResizeObserver(refit);
    resized.observe(wants);
    window.visualViewport?.addEventListener("resize", refit);
    return () => {
      clearTimeout(later);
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
    const was = way.current;
    if (open || element === null || was === null) {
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
    const back = element.animate([frame(was, token(home, "--raised")), frame(boxOf(home), token(home, "--lifted"))], {
      duration: tokenNumber(home, "--motion-snap"),
      delay: tokenNumber(home, "--motion-words"),
      easing: token(home, "--snap"),
      fill: "forwards",
    });
    back.onfinish = () => latest.current.closed();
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
 * what the screen shows, which the keyboard shrinks, and no taller.
 */
export function overThePage(
  from: HTMLElement,
): (wanted: { readonly width: number; readonly height: number }) => Placed {
  return ({ width, height }) => {
    const margin = tokenNumber(from, "--margin");
    const shownTop = window.visualViewport?.offsetTop ?? 0;
    const shownHeight = window.visualViewport?.height ?? innerHeight;
    const tall = Math.min(height, shownHeight - 2 * margin);
    const top = Math.max(shownTop + margin, Math.min(boxOf(from).top, shownTop + shownHeight - margin - tall));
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

// Where an element is on screen and the corners it shows there: a row's are its list's, at the list's ends.
interface Box {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
  readonly corners: string;
}

function boxOf(element: HTMLElement): Box {
  const at = element.getBoundingClientRect();
  const list = element.parentElement?.classList.contains("rows") ? element.parentElement : null;
  let corners = getComputedStyle(element).borderRadius;
  if (list !== null) {
    const round = getComputedStyle(list).borderTopLeftRadius;
    const top = element === list.firstElementChild ? round : "0";
    const bottom = element === list.lastElementChild ? round : "0";
    corners = `${top} ${top} ${bottom} ${bottom}`;
  }
  return { left: at.left, top: at.top, width: at.width, height: at.height, corners };
}

function frame(box: Box, shadow: string): Keyframe {
  return {
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`,
    borderRadius: box.corners,
    boxShadow: shadow,
  };
}

// The token `name` as it applies at `element`, so Reduce motion's timings and the element's scheme hold.
function token(element: HTMLElement, name: string): string {
  return getComputedStyle(element).getPropertyValue(name).trim();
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
