import type { Receipt } from "../world/front_desk_asks";

export interface ReceiptShown extends Receipt {
  readonly when: string;
  readonly startUp: string;
  readonly session: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
}

export function receiptShown(
  receipt: Receipt,
  timeZone: string,
  momentWritten: (written: string) => number,
): ReceiptShown {
  const { started_at, ended_at, start_up_minutes, session_minutes, input_tokens, output_tokens } = receipt;
  return {
    ...receipt,
    when: whenShown(momentWritten(started_at), momentWritten(ended_at), timeZone),
    startUp: `Start-up, ${start_up_minutes} min`,
    session: `Session, ${session_minutes} min`,
    tokensIn: counted.format(input_tokens),
    tokensOut: counted.format(output_tokens),
  };
}

const counted = new Intl.NumberFormat("en-US");

function whenShown(from: number, to: number, timeZone: string): string {
  const day = new Intl.DateTimeFormat("en-US", { timeZone });
  const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone });
  const oneDay = day.format(from) === day.format(to);
  const times = oneDay ? time.formatRange(from, to) : `${time.format(from)} – ${time.format(to)}`;
  return `${day.format(from)}, ${times}`.replace(/\s/g, " ");
}
