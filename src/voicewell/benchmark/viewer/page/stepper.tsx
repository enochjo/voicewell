// Previous and Next, wherever something is stepped through.
import type { ReactNode } from "react";
import { INK, RULE } from "./looks";

// Previous and Next around `children` in one frame, stepping through things named `noun`; an end with none to step to
// is greyed.
export function Stepper({
  noun,
  previous,
  next,
  children,
}: {
  readonly noun: string;
  readonly previous: (() => void) | null;
  readonly next: (() => void) | null;
  readonly children: ReactNode;
}) {
  const step = (way: "left" | "right", to: (() => void) | null) => (
    <button
      type="button"
      title={`${way === "left" ? "Previous" : "Next"} ${noun}`}
      disabled={to === null}
      onClick={() => to?.()}
      style={{
        width: 30,
        height: 30,
        flex: "none",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 0,
        border: "none",
        borderRadius: 7,
        background: "transparent",
        color: to === null ? "#d1d5db" : INK,
        cursor: to === null ? "default" : "pointer",
      }}
    >
      <Chevron way={way} />
    </button>
  );
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        border: `1px solid ${RULE}`,
        borderRadius: 8,
        height: 32,
        boxSizing: "border-box",
        background: "#fff",
        flex: "none",
      }}
    >
      {step("left", previous)}
      {children}
      {step("right", next)}
    </div>
  );
}

// An arrow of Previous and Next, drawn at one size.
function Chevron({ way }: { readonly way: "left" | "right" }) {
  return (
    <svg width="8" height="12" viewBox="0 0 8 12" aria-hidden="true">
      <path
        d={way === "left" ? "M6.5 1 1.5 6l5 5" : "M1.5 1l5 5-5 5"}
        stroke="currentColor"
        strokeWidth="1.8"
        fill="none"
      />
    </svg>
  );
}
