// The Viewer's left column, one accordion of the whole run and the Clip viewed: its first view, its worst-estimated
// Clauses, how every figure moved, its Errors by kind, and the Clip's scores.
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { scoresShown } from "./clip_shown";
import { FirstView, Moved } from "./first_view";
import { ENTRY, HEADED_PANEL, INK, MUTED, NEW_PILL, RULE, STATUS_COLOUR, STILL, scrollTo } from "./looks";
import {
  atError,
  errorsByKind,
  lastAndThisRun,
  type ShownError,
  type Standing,
  type Status,
  worstEstimated,
} from "./run_shown";
import type { ViewerClip, ViewerRun } from "./viewer_file";

// An accordion header's height, in px.
const HEADER = 38;
// The key of the section open at first.
const FIRST_VIEW = "First view";

// One section at a time is open: at first the first view, or the opened Error's kind, which each Error opened anywhere
// opens and scrolls to. A click on anything in it goes where it says.
export function LeftColumn({
  run,
  clip,
  showing,
  standing,
  goTo,
}: {
  readonly run: ViewerRun;
  readonly clip: ViewerClip;
  readonly showing: ReadonlySet<Status>;
  readonly standing: Standing;
  readonly goTo: (standing: Standing) => void;
}) {
  const kinds = errorsByKind(run, showing);
  const { error } = standing;
  const [unfolded, setUnfolded] = useState<string | null>(error?.error.kind ?? FIRST_VIEW);
  const chosen = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (error !== null) {
      setUnfolded(error.error.kind);
      if (chosen.current?.parentElement != null) {
        scrollTo(chosen.current.parentElement, chosen.current);
      }
    }
  }, [error]);
  const sections: readonly { key: string; title: string; aside: ReactNode; body: ReactNode }[] = [
    {
      key: FIRST_VIEW,
      title: run.first_view.verdict,
      aside: <Quiet>last run → this run</Quiet>,
      body: <FirstView run={run} goTo={goTo} />,
    },
    {
      key: "Worst-estimated Clauses",
      title: "Worst-estimated Clauses",
      aside: <Quiet>this run, worst first</Quiet>,
      body: <WorstEstimated run={run} goTo={goTo} />,
    },
    {
      key: "Whole run",
      title: "Every Metric, every Condition",
      aside: <Quiet>{movedCounted(run)}</Quiet>,
      body: <WholeRun run={run} />,
    },
    ...kinds.map(({ kind, newCount, errors }) => ({
      key: kind,
      title: kind,
      aside: (
        <>
          {newCount > 0 ? <span style={NEW_PILL}>{newCount} new</span> : null}
          <span style={{ color: MUTED, fontWeight: 400 }}>{errors.length}</span>
        </>
      ),
      body: errors.map((shown) => {
        const isChosen = error?.error === shown.error;
        return (
          <ErrorEntry
            key={`${shown.error.place} ${shown.error.status} ${shown.error.from_s}`}
            run={run}
            shown={shown}
            chosen={isChosen ? chosen : null}
            open={() => goTo(atError(shown))}
          />
        );
      }),
    })),
    {
      key: "Clip scores",
      title: "This clip's scores",
      aside: <Quiet>this run</Quiet>,
      body: <ClipScores clip={clip} />,
    },
  ];
  return (
    <section style={{ ...HEADED_PANEL, height: "100%", background: "#fafbfc" }}>
      {kinds.length === 0 ? <p style={{ color: MUTED, padding: "0.6em", margin: 0 }}>No Errors to show.</p> : null}
      {sections.map(({ key, title, aside, body }) => {
        const isOpen = unfolded === key;
        return (
          <div
            key={key}
            style={{
              // The open one takes all the room left, sliding as it changes; the rest keep only their header.
              flex: `${isOpen ? 1 : 0} 1 ${HEADER}px`,
              minHeight: HEADER,
              transition: "flex-grow 260ms ease",
              display: "flex",
              flexDirection: "column",
              borderBottom: `1px solid ${RULE}`,
            }}
          >
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setUnfolded(isOpen ? null : key)}
              style={{
                flex: "none",
                height: HEADER,
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "0 10px",
                border: "none",
                background: isOpen ? "#e9edf3" : "#f1f3f6",
                font: "inherit",
                fontSize: 14,
                fontWeight: 700,
                cursor: "pointer",
                textAlign: "left",
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  transition: "transform 200ms",
                  transform: isOpen ? "rotate(90deg)" : "none",
                }}
              >
                ▸
              </span>
              <span style={{ flex: 1 }}>{title}</span>
              {aside}
            </button>
            <div style={{ flex: 1, minHeight: 0, overflowY: "auto", position: "relative", background: "#fff" }}>
              {body}
            </div>
          </div>
        );
      })}
    </section>
  );
}

// The few words beside a section's title.
function Quiet({ children }: { readonly children: ReactNode }) {
  return <span style={{ color: MUTED, fontWeight: 400, fontSize: 12 }}>{children}</span>;
}

// An Error in its kind's list; the one opened, held by `chosen`, also says what the last run and this one showed there.
function ErrorEntry({
  run,
  shown,
  chosen,
  open,
}: {
  readonly run: ViewerRun;
  readonly shown: ShownError;
  readonly chosen: React.RefObject<HTMLButtonElement | null> | null;
  readonly open: () => void;
}) {
  const { status } = shown.error;
  const colour = STATUS_COLOUR[status];
  return (
    <button
      ref={chosen}
      type="button"
      onClick={open}
      style={{
        ...ENTRY,
        padding: "7px 10px",
        borderBottom: "1px solid #eef0f3",
        borderLeft: `4px solid ${chosen === null ? "transparent" : colour}`,
        background: chosen === null ? "transparent" : "#fffbea",
        fontSize: 13,
      }}
    >
      <div style={{ display: "flex", gap: 8, fontSize: 11 }}>
        <span style={{ color: colour, fontWeight: 700 }}>{status.toUpperCase()}</span>
        <span style={{ color: MUTED }}>{shown.where}</span>
      </div>
      <div style={{ opacity: status === "fixed" ? 0.75 : 1 }}>{shown.text}</div>
      {chosen === null
        ? null
        : lastAndThisRun(shown.error, run).map(([which, text]) => (
            <div key={which} style={{ fontSize: 12, marginTop: 3 }}>
              <span style={{ color: MUTED }}>{which}: </span>
              {text}
            </div>
          ))}
    </button>
  );
}

// Each Condition's worst-estimated Clauses, worst first.
function WorstEstimated({ run, goTo }: { readonly run: ViewerRun; readonly goTo: (standing: Standing) => void }) {
  return (
    <div style={{ padding: "6px 0" }}>
      {worstEstimated(run).map(({ condition, clauses }) => (
        <div key={condition} style={{ marginBottom: 6 }}>
          <div style={{ fontSize: 11, color: STILL, margin: "4px 10px" }}>{condition}</div>
          {clauses.length === 0 ? (
            <div style={{ fontSize: 12, color: MUTED, padding: "2px 10px" }}>No Clause estimated.</div>
          ) : null}
          {clauses.map(({ standing, where, text, estimate }) => (
            <button
              key={`${where} ${standing.moment} ${text}`}
              type="button"
              // A new going each time, so going again moves time again.
              onClick={() => goTo({ ...standing })}
              style={{ ...ENTRY, padding: "5px 10px", borderBottom: "1px solid #eef0f3", fontSize: 13 }}
            >
              <div style={{ display: "flex", gap: 8, fontSize: 11 }}>
                <span style={{ color: MUTED }}>{where}</span>
                <span style={{ color: INK, fontWeight: 600, marginLeft: "auto" }}>{estimate}</span>
              </div>
              <div>{text}</div>
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

// How many of the run's figures got better, worse and stayed about the same.
function movedCounted(run: ViewerRun): string {
  return (["better", "worse", "about the same"] as const)
    .map((how) => `${run.whole_run.filter(({ moved }) => moved === how).length} ${how}`)
    .join(" · ");
}

// How each figure moved since the last run, by Condition.
function WholeRun({ run }: { readonly run: ViewerRun }) {
  return (
    <div style={{ padding: "6px 10px" }}>
      {[...new Set(run.whole_run.map(({ condition }) => condition))].map((condition) => (
        <div key={condition} style={{ marginBottom: 6 }}>
          <div style={{ fontSize: 11, color: STILL, marginTop: 4 }}>{condition}</div>
          {run.whole_run
            .filter((mark) => mark.condition === condition)
            .map((mark) => (
              <Moved key={mark.name} name={mark.name} mark={mark} />
            ))}
        </div>
      ))}
    </div>
  );
}

// The Clip's scores in this run, a row per Metric.
function ClipScores({ clip }: { readonly clip: ViewerClip }) {
  const scores = useMemo(() => scoresShown(clip), [clip]);
  const cell = { padding: "3px 8px", borderBottom: "1px solid #f0f0f0" } as const;
  return (
    <table style={{ borderCollapse: "collapse", fontSize: 12, width: "100%", margin: "4px 0" }}>
      <thead>
        <tr>
          {["Metric", ...scores.rows].map((heading) => (
            <th key={heading} style={{ ...cell, textAlign: "left", borderBottom: `1px solid ${RULE}` }}>
              {heading}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {scores.metrics.map(({ name, meaning, byRow }) => (
          <tr key={name}>
            <td style={cell} title={meaning}>
              {name}
            </td>
            {byRow.map((figures, row) => (
              // A Metric's rows never move, so each is known by its place.
              <td key={row} style={cell}>
                {figures}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
