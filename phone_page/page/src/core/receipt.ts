import type { HostKey, Receipt } from "../wire/front_desk_asks";
import { asking } from "./front_desk";
import { type Beginning, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

type ReceiptStands =
  | { readonly kind: "preparing" }
  | { readonly kind: "come_early"; readonly receipt: Receipt }
  | { readonly kind: "awaited" }
  | { readonly kind: "slow" }
  | { readonly kind: "come"; readonly receipt: Receipt; readonly after: "come_early" | "awaited" | "slow" };

interface ReceiptLeadsTo {
  readonly preparing: "come_early" | "awaited";
  readonly come_early: "come";
  readonly awaited: "slow" | "come";
  readonly slow: "come";
  readonly come: never;
}

export type ReceiptPart = StateOf<ReceiptStands>;

export type ReceiptAt<Kind extends ReceiptPart["kind"]> = Extract<ReceiptPart, { readonly kind: Kind }>;

type LeadsReceiptTo<Kind extends ReceiptPart["kind"]> = ReceiptAt<Into<ReceiptLeadsTo, Kind>>;

const { begins, goes } = machine<ReceiptStands, ReceiptLeadsTo, "preparing">(null);

const PREPARING_READ_AFTER_SECONDS = 1.5;

const SLOW_AFTER_SECONDS = 10;

export const receiptPreparing = (key: HostKey): Beginning<ReceiptAt<"preparing">> =>
  begins({ kind: "preparing" }, [
    asking({ kind: "see_receipt", host_key: key }),
    { kind: "later", seconds: PREPARING_READ_AFTER_SECONDS, happening: { kind: "preparing_read" } },
    { kind: "later", seconds: SLOW_AFTER_SECONDS, happening: { kind: "receipt_slow" } },
  ]);

export function receiptOncePreparingRead(was: ReceiptPart): StepTo<ReceiptPart> {
  switch (was.kind) {
    case "preparing":
      return goes(was, { kind: "awaited" }, []);
    case "come_early":
      return comeAfter(was, was.receipt);
    case "awaited":
    case "slow":
    case "come":
      return stays(was, []);
  }
}

export function receiptOnceSlow(was: ReceiptPart): StepTo<ReceiptPart> {
  switch (was.kind) {
    case "awaited":
      return goes(was, { kind: "slow" }, []);
    case "preparing":
    case "come_early":
    case "slow":
    case "come":
      return stays(was, []);
  }
}

export function receiptCome(
  was: ReceiptAt<"preparing" | "awaited" | "slow">,
  receipt: Receipt,
): StepTo<ReceiptAt<"come_early" | "come">> {
  switch (was.kind) {
    case "preparing":
      return goes(was, { kind: "come_early", receipt }, []);
    case "awaited":
    case "slow":
      return comeAfter(was, receipt);
  }
}

const comeAfter = (was: LeadsReceiptTo<"come">, receipt: Receipt): StepTo<ReceiptAt<"come">> =>
  goes(was, { kind: "come", receipt, after: was.kind }, []);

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
