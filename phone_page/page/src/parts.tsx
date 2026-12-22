// The shared parts every place of the Phone page is built from: the main, quiet and danger buttons, the row, the place
// title and calm message, and the text field. They only draw; what they say and what a tap does come from the place using
// them. Their look is parts.css.
import { type InputHTMLAttributes, type ReactNode, type RefObject, useRef } from "react";
import { ChosenIcon, FoldIcon, OpensIcon } from "./icons";
import { type Timed, useChanged } from "./motion";
import { grownFrom } from "./pop_up";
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

/** @public
 * A list of rows on one surface. Every row in it has an icon or none does. In a pop-up it sits on the pop-up itself,
 * unless it is a `card` of its own, as each Receipt is.
 */
export function Rows({ children, card = false }: { readonly children: ReactNode; readonly card?: boolean }) {
  return <div className={card ? "rows card" : "rows"}>{children}</div>;
}

/** @public
 * 4. Row: one line of a list, with an optional icon, its words, value and end mark, and its `look`; a pop-up grows from
 * it by its `name`. With no `onClick` it is only shown.
 */
export function Row({
  icon,
  label,
  value,
  end,
  look,
  name,
  onClick,
}: {
  readonly icon?: ReactNode;
  readonly label: ReactNode;
  readonly value?: string;
  readonly end?: "opens" | "folded" | "unfolded" | "chosen" | "on" | "off" | undefined;
  readonly look?: "danger" | "total" | undefined;
  readonly name?: string;
  readonly onClick?: () => void;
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
      {...grownFrom(name)}
      onClick={onClick}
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

/** @public 6. Place title: one size, at the top of a place, with the `line` that goes with it, if any, close under it.
 */
export function PlaceTitle({ children, line }: { readonly children: ReactNode; readonly line?: ReactNode }) {
  return (
    <header className="place-head">
      <h1 className="place-title">{children}</h1>
      {line === undefined || line === null ? null : <p className="calm">{line}</p>}
    </header>
  );
}

/** @public
 * 8. Place: what it shows, then its `foot`, always in view above the room the menu's button first sits in; `look` names
 * it, and its `role` is a status where it says what happened.
 */
export function PlaceShown({
  look,
  role,
  drawn,
  foot,
  children,
}: {
  readonly look: "start" | "waiting-place" | "session" | "ended";
  readonly role?: "status";
  readonly drawn?: RefObject<HTMLElement | null>;
  readonly foot?: ReactNode;
  readonly children: ReactNode;
}) {
  return (
    <main className={look} role={role} ref={drawn}>
      <div className="place-content">{children}</div>
      <div className="place-foot" role="status">
        {foot}
      </div>
    </main>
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
