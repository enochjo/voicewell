import { Fragment, type ReactNode, useRef } from "react";
import type { Happening } from "../core/happening";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { usePage } from "../world/page_given";
import { FoldIcon } from "./icons";
import { Under } from "./under";
import "./rows.css";

interface RowSaid<Name extends string | number> {
  readonly name: Name;
  readonly icon: ReactNode;
  readonly label: string;
  readonly end: ReactNode;
}

export interface TappableRow<Name extends string | number> extends RowSaid<Name> {
  readonly tapped: Happening;
  readonly danger: boolean;
  readonly opens: ReactNode;
}

export type RowShown<Name extends string | number> = TappableRow<Name> | (RowSaid<Name> & { readonly tapped: null });

export function Rows<Name extends string | number>({
  cards,
  open,
  folds,
}: {
  readonly cards: readonly (readonly RowShown<Name>[])[];
  readonly open: Name | null;
  readonly folds: Timed;
}) {
  return (
    <div className="rows">
      {cards.map((rows, at) => (
        <Fragment key={rows[0]?.name}>
          {at === 0 ? null : <CardsApart folds={folds} />}
          {rows.map((row) => (
            <Row key={row.name} row={row} open={row.name === open} folds={folds} />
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
  row: shown,
  open,
  folds,
}: {
  readonly row: RowShown<string | number>;
  readonly open: boolean;
  readonly folds: Timed;
}) {
  const { icon, label, end } = shown;
  const opens = shown.tapped === null ? null : shown.opens;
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
      {shown.tapped === null ? (
        <div className="row-head">{says}</div>
      ) : (
        <TappableHead row={shown} open={open}>
          {says}
        </TappableHead>
      )}
      {under === null ? null : (
        <Under open={open} folds={folds} foldedAway={opens === null ? foldedAway : null}>
          <div className="row-under">{under}</div>
        </Under>
      )}
    </div>
  );
}

function TappableHead({
  row: { tapped, danger, opens },
  open,
  children,
}: {
  readonly row: TappableRow<string | number>;
  readonly open: boolean;
  readonly children: ReactNode;
}) {
  const { happened } = usePage();
  return (
    <button
      type="button"
      className={danger ? "row-head danger" : "row-head"}
      aria-expanded={opens === null ? undefined : open}
      onClick={() => happened(tapped)}
    >
      {children}
    </button>
  );
}

export const UnderWords = ({ children }: { readonly children: ReactNode }) => (
  <div className="under-words">{children}</div>
);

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
