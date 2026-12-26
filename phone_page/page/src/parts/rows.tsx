import { Fragment, type ReactNode, useRef } from "react";
import type { Happening } from "../core/happening";
import { useChanged } from "../look/hooks/changed";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { useKeptUntilGone } from "../look/motion";
import { usePage } from "../world/page_given";
import { FoldIcon } from "./icons";
import "./rows.css";

export interface RowShown<Name extends string | number> {
  readonly name: Name;
  readonly icon: ReactNode;
  readonly label: string;
  readonly danger: boolean;
  readonly end: ReactNode;
  readonly opens: ReactNode;
  readonly tapped: Happening;
}

export function Rows<Name extends string | number>({
  cards,
  open,
  folds,
}: {
  readonly cards: readonly (readonly RowShown<Name>[])[];
  readonly open: Name | null;
  readonly folds: Timed;
}) {
  const { happened } = usePage();
  return (
    <div className="rows">
      {cards.map((rows, at) => (
        <Fragment key={rows[0]?.name}>
          {at === 0 ? null : <CardsApart folds={folds} />}
          {rows.map((row) => (
            <Row key={row.name} row={row} open={row.name === open} folds={folds} onClick={() => happened(row.tapped)} />
          ))}
        </Fragment>
      ))}
    </div>
  );
}

function CardsApart({ folds }: { readonly folds: Timed }) {
  const apart = useRef<HTMLDivElement>(null);
  useSent(() => [{ part: apart.current, line: apart.current?.offsetTop ?? 0, cuts: null }], folds, null);
  return <div className="cards-apart" ref={apart} />;
}

function Row({
  row: { icon, label, danger, end, opens },
  open,
  folds,
  onClick,
}: {
  readonly row: RowShown<string | number>;
  readonly open: boolean;
  readonly folds: Timed;
  readonly onClick: () => void;
}) {
  const row = useRef<HTMLDivElement>(null);
  const cut = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const fold = useRef<HTMLSpanElement>(null);
  const [under, foldedAway] = useKeptUntilGone(opens);
  const shown = () => cut.current?.parentElement?.offsetHeight ?? 0;
  const before = shown();
  const uncovered = () => (open ? Math.max(before, shown()) : shown());
  useSent(
    () => [
      { part: row.current, line: row.current?.offsetTop ?? 0, cuts: null },
      { part: cut.current, line: uncovered(), cuts: held.current },
    ],
    folds,
    opens === null ? foldedAway : null,
  );
  useChanged(fold, { look: "transform", ...folds, there: null }, open);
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
      {under === null ? null : (
        <div className="row-under" inert={!open}>
          <div className="row-cut" ref={cut}>
            <div className="row-held" ref={held}>
              {under}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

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
