import { Fragment, type ReactNode, useRef } from "react";
import type { Happened, Happening } from "../core/happening";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { usePage } from "../world/page_given";
import { FoldIcon } from "./icons";
import { Under } from "./under";
import "./rows.css";

export interface RowShown<Name extends string | number> {
  readonly name: Name;
  readonly icon: ReactNode;
  readonly label: string;
  readonly danger: boolean;
  readonly end: ReactNode;
  readonly opens: ReactNode;
  readonly tapped: Happening | null;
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
            <Row key={row.name} row={row} open={row.name === open} folds={folds} happened={happened} />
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
  row: { icon, label, danger, end, opens, tapped },
  open,
  folds,
  happened,
}: {
  readonly row: RowShown<string | number>;
  readonly open: boolean;
  readonly folds: Timed;
  readonly happened: Happened;
}) {
  const row = useRef<HTMLDivElement>(null);
  const fold = useRef<HTMLSpanElement>(null);
  const [under, foldedAway] = useKeptUntilGone(opens);
  useSent(() => [{ part: row.current, line: row.current?.offsetTop ?? 0, cuts: null }], folds, null);
  useChanged(fold, { look: "transform", ...folds, there: null }, open);
  const says = (
    <>
      {icon}
      <span className="row-label">{label}</span>
      {end === null ? null : <span className="row-end">{end}</span>}
      {opens === null ? null : (
        <span className="row-fold" ref={fold}>
          <FoldIcon />
        </span>
      )}
    </>
  );
  return (
    <div className="row" ref={row}>
      {tapped === null ? (
        <div className="row-head">{says}</div>
      ) : (
        <button
          type="button"
          className={danger ? "row-head danger" : "row-head"}
          aria-expanded={opens === null ? undefined : open}
          onClick={() => happened(tapped)}
        >
          {says}
        </button>
      )}
      {under === null ? null : (
        <Under open={open} folds={folds} foldedAway={opens === null ? foldedAway : null}>
          <div className="row-under">{under}</div>
        </Under>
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
      <RowLine line={line} note={note} />
      {children}
    </div>
  );
}

export function RowLine({ line, note }: { readonly line: string; readonly note: string | null }) {
  return (
    <div className="row-line">
      <p className={note === null ? undefined : "answered"}>{line}</p>
      <p role="status">{note}</p>
    </div>
  );
}
