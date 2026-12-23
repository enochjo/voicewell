// What a run shows first: a grid with a square for each Condition, a card for each that moved, and those about the same
// in one line; and how a figure moved, as the whole run's list says it too.
import { type ReactNode, useState } from "react";
import { BAD, GOOD, INK, MOVED_COLOUR, MUTED, NEW_PILL, RULE, STILL, TABULAR } from "./looks";
import { conditionAt, type Standing } from "./run_shown";
import type { FirstSquare, ViewerRun, WholeRunMark } from "./viewer_file";

// How each way a Condition moved looks as a square of the grid: its sign, background and ink.
const SQUARE: Readonly<
  Record<FirstSquare["moved"], { readonly sign: string; readonly background: string; readonly ink: string }>
> = {
  worse: { sign: "▼", background: "#fbd5d5", ink: BAD },
  better: { sign: "▲", background: "#d3f0e0", ink: GOOD },
  "about the same": { sign: "·", background: "#eceef2", ink: INK },
};

// The run's first view, under its verdict. A square or card goes to its Condition.
export function FirstView({ run, goTo }: { readonly run: ViewerRun; readonly goTo: (standing: Standing) => void }) {
  const { squares, cards, steady } = run.first_view;
  return (
    <div style={{ padding: "6px 10px", fontSize: 13 }}>
      <Fold title="Grid of every Condition" openAtFirst>
        <table style={{ borderCollapse: "separate", borderSpacing: 3, fontSize: 12 }}>
          <tbody>
            {squares.map(({ name, moved, new_errors }) => (
              <tr key={name}>
                <th style={{ textAlign: "left", fontWeight: 600 }}>{name}</th>
                <td style={{ padding: 0 }}>
                  <button
                    type="button"
                    title={`${name}: ${moved}`}
                    onClick={() => goTo(conditionAt(run, name))}
                    style={{
                      width: "100%",
                      minWidth: 34,
                      height: 28,
                      border: "none",
                      borderRadius: 4,
                      background: SQUARE[moved].background,
                      font: "inherit",
                      fontSize: 13,
                      cursor: "pointer",
                      color: SQUARE[moved].ink,
                    }}
                  >
                    {`${SQUARE[moved].sign}${new_errors > 0 ? new_errors : ""}`}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, fontSize: 11, color: MUTED, margin: "4px 0 8px" }}>
          {Object.entries(SQUARE).map(([moved, { sign }]) => (
            <span key={moved}>
              {sign} {moved}
            </span>
          ))}
          <span>small number: new Errors</span>
        </div>
      </Fold>
      {cards.map(({ name, moved, new_errors, marks }) => (
        <div
          key={name}
          style={{
            border: `1px solid ${RULE}`,
            borderLeft: `4px solid ${MOVED_COLOUR[moved]}`,
            borderRadius: 6,
            padding: "6px 8px",
            margin: "6px 0",
          }}
        >
          <div style={{ display: "flex", gap: 8, fontWeight: 700 }}>
            <span style={{ flex: 1 }}>{name}</span>
            {new_errors > 0 ? (
              <span style={NEW_PILL}>
                {new_errors} new Error{new_errors === 1 ? "" : "s"}
              </span>
            ) : null}
          </div>
          {marks.map((mark) => (
            <Moved key={mark.name} name={`${mark.condition}: ${mark.name}`} mark={mark} />
          ))}
          <button
            type="button"
            onClick={() => goTo(conditionAt(run, name))}
            style={{
              border: "none",
              background: "none",
              padding: 0,
              color: "#2563eb",
              font: "inherit",
              fontSize: 12,
              cursor: "pointer",
            }}
          >
            View it ▸
          </button>
        </div>
      ))}
      {steady.length === 0 ? null : (
        <Fold title={`About the same in ${steady.length}`}>
          {steady.map((name) => (
            <div key={name} style={{ fontSize: 12, color: STILL, padding: "1px 0 1px 16px" }}>
              {name}
            </div>
          ))}
        </Fold>
      )}
    </div>
  );
}

// `children` under their `title`, which folds and unfolds them.
function Fold({
  title,
  openAtFirst = false,
  children,
}: {
  readonly title: string;
  readonly openAtFirst?: boolean;
  readonly children: ReactNode;
}) {
  const [open, setOpen] = useState(openAtFirst);
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        style={{
          display: "flex",
          gap: 6,
          width: "100%",
          padding: "5px 0",
          border: "none",
          background: "none",
          font: "inherit",
          fontSize: 13,
          fontWeight: 600,
          cursor: "pointer",
          textAlign: "left",
        }}
      >
        <span>{open ? "▾" : "▸"}</span>
        <span>{title}</span>
      </button>
      {open ? children : null}
    </>
  );
}

// A figure, by `name`, and its move since the last run, as the run's comparison judged it; the figure alone with no last
// run.
export function Moved({ name, mark }: { readonly name: string; readonly mark: WholeRunMark }) {
  const { last_run, this_run, moved } = mark;
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12, padding: "2px 0" }}>
      <span>{name}</span>
      <span style={TABULAR}>
        {last_run !== null && <span style={{ color: STILL }}>{last_run} → </span>}
        <b>{this_run}</b>{" "}
        <span style={{ color: MOVED_COLOUR[moved], fontSize: "0.85em" }}>
          {moved === "about the same" ? "≈ about the same" : moved}
        </span>
      </span>
    </div>
  );
}
