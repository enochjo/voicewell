// A Receipt in words.
import type { SignedIn } from "../world/phone_link";

/** One session's Receipt, figure by figure, as the Front desk hands it over. */
export type Receipt = SignedIn["receipts"][number];

/** A Receipt as the page words it, over its own figures. */
export interface ReceiptShown extends Receipt {
  // When the session was, from its start to its end.
  readonly when: string;
  // The start-up and the session, each with its minutes.
  readonly startUp: string;
  readonly session: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
}

/** @public `receipt` in words, on a phone in `timeZone`. */
export function receiptShown(receipt: Receipt, timeZone: string): ReceiptShown {
  const { started_at, ended_at, start_up_minutes, session_minutes, input_tokens, output_tokens } = receipt;
  return {
    ...receipt,
    when: whenShown(started_at, ended_at, timeZone),
    startUp: `Start-up, ${start_up_minutes} min`,
    session: `Session, ${session_minutes} min`,
    tokensIn: counted.format(input_tokens),
    tokensOut: counted.format(output_tokens),
  };
}

const counted = new Intl.NumberFormat("en-US");

// Dated by its start alone, though the session went on past midnight.
function whenShown(started: string, ended: string, timeZone: string): string {
  // biome-ignore lint/style/noRestrictedGlobals: it reads the Receipt's own moments, not the time now.
  const [from, to] = [new Date(started), new Date(ended)] as const;
  const day = new Intl.DateTimeFormat("en-US", { timeZone });
  const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone });
  const oneDay = day.format(from) === day.format(to);
  const times = oneDay ? time.formatRange(from, to) : `${time.format(from)} – ${time.format(to)}`;
  // The narrow spaces it sets are as wide as any other on a till's paper.
  return `${day.format(from)}, ${times}`.replace(/\s/g, " ");
}
