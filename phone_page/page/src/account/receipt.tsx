import type { ReactNode } from "react";
import type { ReceiptShown, TimeShown } from "../core/receipt";
import { clock } from "../world/clock";
import type { World } from "../world/world";
import "./receipt.css";

export function timeShown({ timeZone }: World): TimeShown {
  return { zone: timeZone(), momentWritten: clock.momentWritten };
}

export function ReceiptPaper({ receipt: shown }: { readonly receipt: ReceiptShown }) {
  return (
    <section className="receipt" aria-label="Receipt">
      <p className="receipt-name">VOICEWELL</p>
      <p className="receipt-middle made-name">{shown.group}</p>
      <Rule double={true} />
      <p className="receipt-middle">{shown.when}</p>
      <Rule double={false} />
      <Line kind="head" of="Graphics card" is={shown.graphics_card} />
      {shown.models === null ? null : <Line kind="figure" of="Models" is={shown.models} />}
      <Line kind="figure" of="Hourly rate" is={shown.hourly_price} />
      <Line kind="figure" of={shown.startUp} is={shown.start_up_cost} />
      <Line kind="figure" of={shown.session} is={shown.session_cost} />
      <Rule double={false} />
      <Line kind="head" of="Translation" is={shown.translator} />
      <Line kind="figure" of={`${shown.tokensIn} tokens in`} is={`${shown.input_price}/million`} />
      <Line kind="figure" of={`${shown.tokensOut} tokens out`} is={`${shown.output_price}/million`} />
      <Line kind="figure" of="Cost" is={shown.translation_cost} />
      <Rule double={false} />
      <Line kind="total" of="Total" is={shown.total} />
      <Rule double={true} />
      <Line kind="figure" of="Credits before" is={shown.credits_before} />
      <Line kind="figure" of="Credits left" is={shown.credits_after} />
      <Rule double={false} />
      <p className="receipt-middle">Thank you for using Voicewell!</p>
    </section>
  );
}

export function ReceiptInShort({ receipt: shown }: { readonly receipt: ReceiptShown }) {
  return (
    <div className="receipt-short">
      <div>
        <Line kind="head" of={shown.graphics_card} is={`${shown.hourly_price}/hour`} />
        {shown.models === null ? null : <Line kind="figure" of="Models" is={shown.models} />}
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
    <p className={`receipt-line ${kind}`}>
      <span>{of}</span> <span>{is}</span>
    </p>
  );
}

function Rule({ double }: { readonly double: boolean }) {
  return <div className={double ? "receipt-rule double" : "receipt-rule"} aria-hidden={true} />;
}
