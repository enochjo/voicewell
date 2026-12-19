// The eight shared parts every place of the Phone page is built from: the main, quiet and danger buttons, the row, the
// panel, the screen title and calm message, the text field and the start-up bar. They only draw; what they say and
// what a tap does come from the place using them. Their look is parts.css.
import { type CSSProperties, type InputHTMLAttributes, type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { ChosenIcon, FoldIcon, OpensIcon } from "./icons";
import { tokenNumber } from "./token_values";
import "./parts.css";

/**
 * 1. Main button: the one thing to do on a place, filled with the Voicewell colour, with an icon before its words.
 * With no `onClick` it sends the form it ends.
 */
export function MainButton({
  children,
  icon,
  onClick,
}: {
  readonly children: ReactNode;
  readonly icon?: ReactNode;
  readonly onClick?: () => void;
}) {
  return (
    <button type={onClick === undefined ? "submit" : "button"} className="main-button" onClick={onClick}>
      {icon}
      {children}
    </button>
  );
}

/** 2. Quiet button: a second thing to do, the same shape tinted with the Voicewell colour; never bare words. */
export function QuietButton({ children, onClick }: { readonly children: ReactNode; readonly onClick?: () => void }) {
  return (
    <button type="button" className="quiet-button" onClick={onClick}>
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

/** A list of rows on one surface. Every row in it has an icon or none does. */
export function Rows({ children }: { readonly children: ReactNode }) {
  return <div className="rows">{children}</div>;
}

/**
 * 4. Row: one line of a list, with an optional icon, its words, value and end mark, and its `look`. Tapped, it hands
 * `onClick` itself, for a panel to grow from; with no `onClick` it is only shown.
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
  readonly look?: "danger" | "action" | "total" | undefined;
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
 * 5. Panel: grows out of `from` over a still, frosted page, within what the keyboard leaves shown; closing, tapping
 * outside or as `children` asks, it snaps back onto `from`, and `closed` is told.
 */
export function Panel({
  from,
  closed,
  children,
}: {
  readonly from: HTMLElement;
  readonly closed: () => void;
  readonly children: (close: () => void) => ReactNode;
}) {
  const shape = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const way = useRef<{ readonly end: Box } | null>(null);
  const [open, setOpen] = useState(false);
  const [words, setWords] = useState(false);

  // Opening: what was tapped is hidden, and the panel, drawn exactly over it with its corners, grows out of it; the
  // words come in once it has mostly grown. It grows once, from what was tapped as it opened.
  useLayoutEffect(() => {
    const element = shape.current;
    const inner = content.current;
    if (element === null || inner === null) {
      return;
    }
    const start = boxOf(from);
    const margin = tokenNumber(from, "--margin");
    // Inside what the screen shows, which the keyboard shrinks.
    const fitted = (top: number, tall: number) => {
      const shownTop = window.visualViewport?.offsetTop ?? 0;
      const shownHeight = window.visualViewport?.height ?? innerHeight;
      return Math.max(shownTop + margin, Math.min(top, shownTop + shownHeight - margin - tall));
    };
    const end: Box = {
      left: (document.documentElement.clientWidth - inner.offsetWidth) / 2,
      top: fitted(start.top, inner.offsetHeight),
      width: inner.offsetWidth,
      height: inner.offsetHeight,
      corners: token(from, "--container-r"),
    };
    way.current = { end };
    from.style.visibility = "hidden";
    document.documentElement.classList.add("held");
    setOpen(true);
    const grow = tokenNumber(from, "--motion-grow");
    element.animate([frame(start, token(from, "--lifted")), frame(end, token(from, "--raised"))], {
      duration: grow,
      easing: token(from, "--spring"),
      fill: "forwards",
    });
    const later = setTimeout(() => setWords(true), grow * 0.4);
    const refit = () => {
      const was = way.current;
      if (was === null) {
        return;
      }
      const now = { ...was.end, top: fitted(was.end.top, inner.offsetHeight), height: inner.offsetHeight };
      if (Math.abs(now.height - was.end.height) < 1 && Math.abs(now.top - was.end.top) < 1) {
        return;
      }
      element.animate([frame(was.end, token(from, "--raised")), frame(now, token(from, "--raised"))], {
        duration: grow,
        easing: token(from, "--spring"),
        fill: "forwards",
      });
      way.current = { end: now };
    };
    const resized = new ResizeObserver(refit);
    resized.observe(inner);
    window.visualViewport?.addEventListener("resize", refit);
    return () => {
      clearTimeout(later);
      resized.disconnect();
      window.visualViewport?.removeEventListener("resize", refit);
    };
  }, []);

  const close = () => {
    const element = shape.current;
    const was = way.current;
    if (element === null || was === null) {
      return;
    }
    way.current = null;
    setWords(false);
    setOpen(false);
    // Measured again, in case what it grew from moved while the panel was open.
    const home = boxOf(from);
    const back = element.animate([frame(was.end, token(from, "--raised")), frame(home, token(from, "--lifted"))], {
      duration: tokenNumber(from, "--motion-snap"),
      delay: tokenNumber(from, "--motion-words"),
      easing: token(from, "--snap"),
      fill: "forwards",
    });
    back.onfinish = () => {
      from.style.visibility = "";
      document.documentElement.classList.remove("held");
      closed();
    };
  };

  return (
    <>
      <button type="button" aria-label="Close" className={open ? "panel-veil open" : "panel-veil"} onClick={close} />
      <div className="panel" ref={shape} role="dialog">
        <div className={words ? "panel-inner" : "panel-inner hidden"} ref={content}>
          {children(close)}
        </div>
      </div>
    </>
  );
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

/** 6. Screen title: one size, at the top of a place. */
export function ScreenTitle({ children }: { readonly children: ReactNode }) {
  return <h1 className="screen-title">{children}</h1>;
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

/**
 * 8. The start-up bar: filled as far as `filled`, 0 to 1, in neutral, saying `words`; once `ready`, the Voicewell
 * colour and a button tapped for `onTap`.
 */
export function StartupBar({
  words,
  filled,
  ready,
  onTap,
}: {
  readonly words: string;
  readonly filled: number;
  readonly ready: boolean;
  readonly onTap: () => void;
}) {
  return (
    <button
      type="button"
      className="startup-bar"
      data-ready={ready}
      disabled={!ready}
      onClick={onTap}
      // biome-ignore lint/style/noInlineStyles: only how far the bar is filled, known as the page runs.
      style={{ "--filled": `${filled * 100}%` } as CSSProperties}
    >
      <span className="startup-fill" />
      {/* A new step's words fade in; the same words stay put as the bar fills. */}
      <span className="startup-words" key={words} aria-live="polite">
        {words}
      </span>
    </button>
  );
}
