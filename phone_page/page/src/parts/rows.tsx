import { Fragment, type ReactNode, useRef } from "react";
import type { Reported, Told } from "../core/happening";
import type { MemberShown } from "../core/members";
import type { ReceiptShown } from "../core/receipt";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { usePage } from "../world/page_given";
import { FoldIcon } from "./icons";
import { Switch } from "./parts";
import { Under } from "./under";
import "./rows.css";

type RowEnd =
  | { readonly kind: "says"; readonly says: string | ReceiptShown["total"] }
  | { readonly kind: "switch"; readonly on: boolean };

export interface RowShown<Name extends string | number> {
  readonly name: Name;
  readonly icon: ReactNode;
  readonly label: string | MemberShown["name"];
  readonly danger: boolean;
  readonly end: RowEnd | null;
  readonly opens: ReactNode;
  readonly tapped: Reported;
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

function SwitchNamed({ on }: { readonly on: boolean }) {
  return (
    <span role="img" aria-label={on ? "On" : "Off"}>
      <Switch on={on} />
    </span>
  );
}

function CardsApart({ folds }: { readonly folds: Timed }) {
  const apart = useRef<HTMLDivElement>(null);
  useSent(() => [{ part: apart.current, line: apart.current?.offsetTop ?? 0, cuts: null }], folds, null);
  return <div className="cards-apart" ref={apart} />;
}

function Row<Name extends string | number>({
  row: { icon, label, danger, end, opens },
  open,
  folds,
  onClick,
}: {
  readonly row: RowShown<Name>;
  readonly open: boolean;
  readonly folds: Timed;
  readonly onClick: () => Told;
}) {
  const row = useRef<HTMLDivElement>(null);
  const fold = useRef<HTMLSpanElement>(null);
  const { drawAgain } = usePage();
  const { kept: under, gone: foldedAway } = useKeptUntilGone(opens, drawAgain);
  useSent(() => [{ part: row.current, line: row.current?.offsetTop ?? 0, cuts: null }], folds, null);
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
        {end === null ? null : (
          <span className="row-end">{end.kind === "says" ? end.says : <SwitchNamed on={end.on} />}</span>
        )}
        {opens === null ? null : (
          <span className="row-fold" ref={fold}>
            <FoldIcon />
          </span>
        )}
      </button>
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
      <div className="row-line">
        <p className={note === null ? undefined : "answered"}>{line}</p>
        <p role="status">{note}</p>
      </div>
      {children}
    </div>
  );
}
