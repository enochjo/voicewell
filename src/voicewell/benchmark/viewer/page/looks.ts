// The Viewer's look: its one palette, and the boxes, buttons and words drawn alike wherever they show.
import type { ErrorFound, WholeRunMark } from "./viewer_file";

// Ink, muted text and rules; good, so-so and bad, wherever something is judged; grey for what holds still.
export const INK = "#111827";
export const MUTED = "#6b7280";
export const RULE = "#e5e7eb";
export const GOOD = "#1a9b5b";
export const AMBER = "#e0a100";
export const BAD = "#d93b3b";
export const STILL = "#7a8194";

// Each status's colour, wherever an Error shows.
export const STATUS_COLOUR: Readonly<Record<ErrorFound["status"], string>> = {
  new: BAD,
  "still there": STILL,
  fixed: GOOD,
  found: AMBER,
};
// The colour of how a figure moved since the last run.
export const MOVED_COLOUR: Readonly<Record<WholeRunMark["moved"], string>> = {
  better: GOOD,
  worse: BAD,
  "about the same": STILL,
};

// The iPhone 14 Pro's screen, in points, whose shape the phone keeps at any width.
export const PHONE = { width: 393, height: 852 };

export const PANEL = {
  boxSizing: "border-box",
  overflowY: "auto",
  border: `1px solid ${RULE}`,
  borderRadius: "10px",
  padding: "0.6em",
  background: "#fff",
} as const;

// A panel holding a header over what scrolls beneath it.
export const HEADED_PANEL = {
  ...PANEL,
  padding: 0,
  display: "flex",
  flexDirection: "column",
  overflow: "hidden",
} as const;

// A small control's one look, as the timeline's zoom buttons have it.
export const CONTROL = {
  height: 32,
  boxSizing: "border-box",
  border: `1px solid ${RULE}`,
  borderRadius: "8px",
  background: "#fff",
  fontSize: "14px",
  padding: "0 10px",
  whiteSpace: "nowrap",
  display: "inline-flex",
  alignItems: "center",
  cursor: "pointer",
} as const;

// An entry of a list that a click goes to, filling its row.
export const ENTRY = {
  display: "block",
  width: "100%",
  textAlign: "left",
  border: "none",
  background: "transparent",
  cursor: "pointer",
  font: "inherit",
} as const;

// A count of what is new, in a pill.
export const NEW_PILL = { background: BAD, color: "#fff", borderRadius: 10, padding: "1px 7px", fontSize: 12 } as const;

// Figures that change in place, so they never shift what is beside them.
export const TABULAR = { fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" } as const;

// Brings `entry` into view in its scrolling `list`, a quarter of the way down, unless it is in view; the page itself
// never scrolls.
export function scrollTo(list: HTMLElement, entry: HTMLElement) {
  if (entry.offsetTop < list.scrollTop || entry.offsetTop + entry.offsetHeight > list.scrollTop + list.clientHeight) {
    list.scrollTop = entry.offsetTop - list.clientHeight / 4;
  }
}
