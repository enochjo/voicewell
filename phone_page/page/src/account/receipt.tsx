import type { ReactNode } from "react";
import type { ReceiptShown, TimeShown } from "../core/receipt";
import { worn } from "../look/worn";
import { clock } from "../world/clock";
import type { WorldOfViews } from "../world/world";
import "./receipt.css";

export function timeShown({ timeZone }: WorldOfViews): TimeShown {
  return { zone: timeZone(), momentWritten: clock.momentWritten };
}

export function ReceiptPaper({ receipt: shown }: { readonly receipt: ReceiptShown }) {
  return (
    <section className="receipt" aria-label="Receipt">
      <p className="receipt-name">Voicewell</p>
      <p className="receipt-middle made-name">{shown.group}</p>
      <DoubleRule />
      <p className="receipt-middle">{shown.when}</p>
      <Rule />
      <Line kind="head" of="Graphics card" is={shown.graphics_card} />
      <Line kind="figure" of="Hourly rate" is={shown.hourly_price} />
      <Line kind="figure" of={shown.startUp} is={shown.start_up_cost} />
      <Line kind="figure" of={shown.session} is={shown.session_cost} />
      <Rule />
      <Line kind="head" of="Translation" is={shown.translator} />
      <Line kind="figure" of={shown.saidIn} is={shown.perMillionIn} />
      <Line kind="figure" of={shown.saidOut} is={shown.perMillionOut} />
      <Line kind="figure" of="Cost" is={shown.translation_cost} />
      <Rule />
      <Line kind="total" of="Total" is={shown.total} />
      <DoubleRule />
      <Line kind="figure" of="Credits before" is={shown.credits_before} />
      <Line kind="figure" of="Credits left" is={shown.credits_after} />
      <Rule />
      <p className="receipt-middle">Thank you for using Voicewell.</p>
    </section>
  );
}

export function ReceiptInShort({ receipt: shown }: { readonly receipt: ReceiptShown }) {
  return (
    <div className="receipt-short">
      <div>
        <Line kind="head" of={shown.graphics_card} is={shown.perHour} />
        <Line kind="figure" of={shown.startUp} is={shown.start_up_cost} />
        <Line kind="figure" of={shown.session} is={shown.session_cost} />
      </div>
      <div>
        <Line kind="head" of={shown.translator} is={shown.translation_cost} />
        <Line kind="figure" of="Tokens in" is={shown.tokensIn} />
        <Line kind="figure" of="Tokens out" is={shown.tokensOut} />
      </div>
    </div>
  );
}

const LOOKS_AS = { figure: null, head: "head", total: "total" } as const;

function Line({
  kind,
  of,
  is,
}: {
  readonly kind: "figure" | "head" | "total";
  readonly of: ReactNode;
  readonly is: ReactNode;
}) {
  return (
    <p className={worn("receipt-line", LOOKS_AS[kind])}>
      <span>{of}</span> <span>{is}</span>
    </p>
  );
}

const Rule = () => <div className="receipt-rule" aria-hidden={true} />;

const DoubleRule = () => <div className="receipt-rule double" aria-hidden={true} />;
