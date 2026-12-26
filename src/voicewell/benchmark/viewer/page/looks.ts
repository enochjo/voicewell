import type { ErrorFound, Lane } from "./viewer_file";

export const INK = "#111827";
export const MUTED = "#6b7280";
export const RULE = "#e5e7eb";
export const GOOD = "#1a9b5b";
const AMBER = "#e0a100";
export const BAD = "#d93b3b";
export const STILL = "#7a8194";
export const DRIFT = "#e67e22";

export const STATUS_COLOUR: Readonly<Record<ErrorFound["status"], string>> = {
  new: BAD,
  "still there": STILL,
  fixed: GOOD,
  found: AMBER,
};

export const LANE_LOOK: Readonly<Record<Lane, { readonly name: string; readonly colour: string }>> = {
  Hearing: { name: "Heard", colour: "#2b7bd6" },
  "Who said it": { name: "Who said it", colour: "#8e44ad" },
  Lines: { name: "Saved", colour: "#1e9e5a" },
  Translation: { name: "Translation", colour: "#d68a00" },
};

export function hatched(colour: string): string {
  return `repeating-linear-gradient(45deg, #fff 0 4px, ${colour}44 4px 8px)`;
}

export const PHONE = { width: 393, height: 852 };

export const PANEL = {
  boxSizing: "border-box",
  overflowY: "auto",
  border: `1px solid ${RULE}`,
  borderRadius: "10px",
  padding: "0.6em",
  background: "#fff",
} as const;

export const HEADED_PANEL = {
  ...PANEL,
  padding: 0,
  display: "flex",
  flexDirection: "column",
  overflow: "hidden",
} as const;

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

export const ENTRY = {
  display: "block",
  width: "100%",
  textAlign: "left",
  border: "none",
  background: "transparent",
  cursor: "pointer",
  font: "inherit",
} as const;

export const NEW_PILL = { background: BAD, color: "#fff", borderRadius: 10, padding: "1px 7px", fontSize: 12 } as const;
