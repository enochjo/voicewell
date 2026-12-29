import type { Receipt } from "../wire/front_desk_asks";
import { type Beginning, type Into, machine, type StateOf } from "./machine";

type ReceiptStands =
  | { readonly kind: "preparing" }
  | { readonly kind: "slow" }
  | { readonly kind: "come"; readonly receipt: Receipt; readonly after: "preparing" | "slow" };

interface ReceiptLeadsTo {
  readonly preparing: "slow" | "come";
  readonly slow: "come";
  readonly come: never;
}

export type ReceiptPart = StateOf<ReceiptStands>;

export type ReceiptAt<Kind extends ReceiptPart["kind"]> = Extract<ReceiptPart, { readonly kind: Kind }>;

type LeadsReceiptTo<Kind extends ReceiptPart["kind"]> = ReceiptAt<Into<ReceiptLeadsTo, Kind>>;

const { begins, goes } = machine<ReceiptStands, ReceiptLeadsTo, "preparing">();

export const receiptPreparing: Beginning<ReceiptAt<"preparing">> = begins({ kind: "preparing" });

export const receiptSlow = (was: LeadsReceiptTo<"slow">): ReceiptAt<"slow"> => goes(was, { kind: "slow" });

export const receiptCome = (was: LeadsReceiptTo<"come">, receipt: Receipt): ReceiptAt<"come"> =>
  goes(was, { kind: "come", receipt, after: was.kind });

export interface ReceiptShown extends Receipt {
  readonly when: string;
  readonly startUp: string;
  readonly session: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
}

export interface TimeShown {
  readonly zone: string;
  readonly momentWritten: (written: string) => number;
}

export function receiptShown(receipt: Receipt, { zone, momentWritten }: TimeShown): ReceiptShown {
  const { started_at, ended_at, start_up_minutes, session_minutes, input_tokens, output_tokens } = receipt;
  return {
    ...receipt,
    when: whenShown({ from: momentWritten(started_at), to: momentWritten(ended_at) }, zone),
    startUp: `Start-up, ${start_up_minutes} min`,
    session: `Session, ${session_minutes} min`,
    tokensIn: counted.format(input_tokens),
    tokensOut: counted.format(output_tokens),
  };
}

const counted = new Intl.NumberFormat("en-US");

function whenShown({ from, to }: { readonly from: number; readonly to: number }, timeZone: string): string {
  const day = new Intl.DateTimeFormat("en-US", { timeZone });
  const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone });
  const oneDay = day.format(from) === day.format(to);
  const times = oneDay ? time.formatRange(from, to) : `${time.format(from)} – ${time.format(to)}`;
  return `${day.format(from)}, ${times}`.replace(/\s/g, " ");
}
