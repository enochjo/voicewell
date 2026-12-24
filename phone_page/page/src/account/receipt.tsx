// A Receipt: whole at the end of its session, and in short in the Account. Its look is receipt.css.
import type { ReactNode } from "react";
import { type ReceiptShown, receiptShown } from "../core/receipt";
import type { Receipt } from "../world/front_desk_asks";
import "./receipt.css";

const inWords = (receipt: Receipt): ReceiptShown =>
  receiptShown(receipt, Intl.DateTimeFormat().resolvedOptions().timeZone);

/** `receipt`, as a till prints it. */
export function ReceiptPaper({ receipt }: { readonly receipt: Receipt }) {
  const shown = inWords(receipt);
  return (
    <section className="receipt" aria-label="Receipt">
      <p className="receipt-name">VOICEWELL</p>
      <p className="receipt-middle made-name">{shown.group}</p>
      <Rule double />
      <p className="receipt-middle">{shown.when}</p>
      <Rule />
      <Line kind="head" of="Graphics card" is={shown.graphics_card} />
      <Line of="Hourly rate" is={shown.hourly_price} />
      <Line of={shown.startUp} is={shown.start_up_cost} />
      <Line of={shown.session} is={shown.session_cost} />
      <Rule />
      <Line kind="head" of="Translation" is={shown.translator} />
      <Line of={`${shown.tokensIn} tokens in`} is={`${shown.input_price}/million`} />
      <Line of={`${shown.tokensOut} tokens out`} is={`${shown.output_price}/million`} />
      <Line of="Cost" is={shown.translation_cost} />
      <Rule />
      <Line kind="total" of="Total" is={shown.total} />
      <Rule double />
      <Line of="Credits before" is={shown.credits_before} />
      <Line of="Credits left" is={shown.credits_after} />
      <Rule />
      <p className="receipt-middle">Thank you for using Voicewell!</p>
    </section>
  );
}

/** What `receipt` charged for, in short. */
export function ReceiptInShort({ receipt }: { readonly receipt: Receipt }) {
  const shown = inWords(receipt);
  return (
    <div className="receipt-short">
      <div>
        <Line kind="head" of={shown.graphics_card} is={`${shown.hourly_price}/hour`} />
        <Line of={shown.startUp} is={shown.start_up_cost} />
        <Line of={shown.session} is={shown.session_cost} />
      </div>
      <div>
        <Line kind="head" of={shown.translator} is={shown.translation_cost} />
        <Line of="Tokens in" is={shown.tokensIn} />
        <Line of="Tokens out" is={shown.tokensOut} />
      </div>
    </div>
  );
}

// One line of a Receipt: what it is `of`, and what that `is`.
function Line({
  kind = "figure",
  of,
  is,
}: {
  readonly kind?: "figure" | "head" | "total";
  readonly of: ReactNode;
  readonly is: ReactNode;
}) {
  return (
    <p className={`receipt-line ${kind}`}>
      <span>{of}</span> <span>{is}</span>
    </p>
  );
}

// A line ruled across the paper in a till's own characters.
function Rule({ double = false }: { readonly double?: boolean }) {
  return <div className={double ? "receipt-rule double" : "receipt-rule"} aria-hidden />;
}
