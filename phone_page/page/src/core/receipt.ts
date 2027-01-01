import type { Receipt } from "../wire/front_desk_asks";
import { speechModelsNamed } from "./speech_models";

export interface ReceiptShown extends Receipt {
  readonly when: string;
  readonly startUp: string;
  readonly session: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
  readonly models: string | null;
}

export interface TimeShown {
  readonly zone: string;
  readonly momentWritten: (written: string) => number;
}

export function receiptShown(receipt: Receipt, { zone, momentWritten }: TimeShown): ReceiptShown {
  const { started_at, start_up_minutes, session_minutes, input_tokens, output_tokens, speech_models } = receipt;
  return {
    ...receipt,
    when: whenShown(momentWritten(started_at), zone),
    startUp: `Start-up, ${start_up_minutes} min`,
    session: `Session, ${session_minutes} min`,
    tokensIn: counted.format(input_tokens),
    tokensOut: counted.format(output_tokens),
    models: speech_models === null ? null : speechModelsNamed(speech_models),
  };
}

const counted = new Intl.NumberFormat("en-US");

function whenShown(moment: number, timeZone: string): string {
  const written = new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  });
  return written.format(moment).replace(/\s/g, " ");
}
