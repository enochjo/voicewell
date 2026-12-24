// A list of choices, on Start for the Account and in the Menu for a session. Each is a row that opens in place, or does
// what it says at once. Its look is rows.css.
import { Fragment, type ReactNode, useRef } from "react";
import { type Timed, useChanged, useSent } from "../look/motion";
import { FoldIcon } from "./icons";
import "./rows.css";

/** One row, by its `name`. */
export interface RowShown<Name extends string> {
  readonly name: Name;
  readonly icon: ReactNode;
  readonly label: string;
  /** Whether it ends, deletes or can't be undone, so is red. */
  readonly danger: boolean;
  /** What stands at its end, such as its value, or null. */
  readonly end: ReactNode;
  /** What it opens on, under it; null for one a tap does at once. */
  readonly opens: ReactNode;
}

/** The list of rows on each of `cards`, the one named `open` open, or none, folding as `folds` says. A tap calls `tapped`
 * with its row. */
export function Rows<Name extends string>({
  cards,
  open,
  folds,
  tapped,
}: {
  readonly cards: readonly (readonly RowShown<Name>[])[];
  readonly open: Name | null;
  readonly folds: Timed;
  readonly tapped: (name: Name) => void;
}) {
  return (
    <div className="rows">
      {cards.map((rows, at) => (
        <Fragment key={at}>
          {at === 0 ? null : <CardsApart folds={folds} />}
          {rows.map((row) => (
            <Row key={row.name} row={row} open={row.name === open} folds={folds} onClick={() => tapped(row.name)} />
          ))}
        </Fragment>
      ))}
    </div>
  );
}

// What parts a card from the one over it. It moves with the rows around it.
function CardsApart({ folds }: { readonly folds: Timed }) {
  const apart = useRef<HTMLDivElement>(null);
  useSent(() => [[apart.current, apart.current?.offsetTop ?? 0]], folds);
  return <div className="cards-apart" ref={apart} />;
}

function Row({
  row: { icon, label, danger, end, opens },
  open,
  folds,
  onClick,
}: {
  readonly row: RowShown<string>;
  readonly open: boolean;
  readonly folds: Timed;
  readonly onClick: () => void;
}) {
  const row = useRef<HTMLDivElement>(null);
  const cut = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const fold = useRef<HTMLSpanElement>(null);
  // How much shows of what is under it. While it stays open, that never shrinks back.
  const shown = () => cut.current?.parentElement?.offsetHeight ?? 0;
  const before = shown();
  const uncovered = () => (open ? Math.max(before, shown()) : shown());
  // Rows move to their new places, while `cut` uncovers `held` from the top down. `held` itself stands still.
  useSent(
    () => [
      [row.current, row.current?.offsetTop ?? 0],
      [cut.current, uncovered(), held.current],
    ],
    folds,
  );
  useChanged(fold, "transform", folds, [open]);
  return (
    <div className="row" ref={row}>
      <button
        type="button"
        className={danger ? "row-head danger" : "row-head"}
        aria-expanded={opens === null ? undefined : open}
        onClick={onClick}
      >
        {icon}
        <span className="row-label" data-strongest={label}>
          {label}
        </span>
        {end === null ? null : <span className="row-end">{end}</span>}
        {opens === null ? null : (
          <span className="row-fold" ref={fold}>
            <FoldIcon />
          </span>
        )}
      </button>
      {opens === null ? null : (
        <div className="row-under" inert={!open}>
          <div className="row-cut" ref={cut}>
            <div className="row-held" ref={held}>
              {opens}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/** What most rows open on: a short `line` over what it is about. A `note` on how that went takes the line's place, and at
 * least its room, so what is under it stays put. */
export function RowSays({
  line,
  note,
  children,
}: {
  readonly line: string;
  readonly note: string | null;
  readonly children?: ReactNode;
}) {
  return (
    <div className="row-says">
      <div className="row-line">
        <p className={note === null ? undefined : "answered"}>{line}</p>
        <p role="status">{note}</p>
      </div>
      {children}
    </div>
  );
}
