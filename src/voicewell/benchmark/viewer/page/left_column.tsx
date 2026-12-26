import type { ReactNode } from "react";
import { figuresSaid } from "./clip_shown";
import { useScrollToChosen } from "./hooks/scrolling";
import { ENTRY, HEADED_PANEL, INK, MUTED, NEW_PILL, RULE, STATUS_COLOUR, STILL } from "./looks";
import {
  atError,
  errorsByKind,
  lastAndThisRun,
  type Section,
  type ShownError,
  type Standing,
  type Status,
  worstEstimated,
} from "./run_shown";
import type { ViewedRun } from "./viewed_run";
import { errorKinds, type ViewerClip } from "./viewer_file";

const HEADER = 38;
const FIXED_OPACITY = 0.75;

export function LeftColumn({
  run,
  clip,
  showing,
  standing,
  goTo,
  unfold,
}: {
  readonly run: ViewedRun;
  readonly clip: ViewerClip;
  readonly showing: ReadonlySet<Status>;
  readonly standing: Standing;
  readonly goTo: (standing: Standing) => void;
  readonly unfold: (section: Section | null) => void;
}) {
  const kinds = errorsByKind(run, showing);
  const { error, unfolded } = standing;
  const chosen = useScrollToChosen(error);
  const sections: readonly { key: Section; title: string; aside: ReactNode; body: ReactNode }[] = [
    {
      key: "worst_estimated",
      title: "Worst-estimated Clauses",
      aside: <Quiet>this run, worst first</Quiet>,
      body: <WorstEstimated run={run} goTo={goTo} />,
    },
    ...kinds.map(({ kind, newCount, errors }) => ({
      key: kind,
      title: errorKinds[kind].name,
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
            key={`${shown.error.clip.name} ${shown.error.status} ${shown.error.at} ${shown.error.said}`}
            run={run}
            shown={shown}
            chosen={isChosen ? chosen : null}
            open={() => goTo(atError(shown))}
          />
        );
      }),
    })),
    {
      key: "clip_scores",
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
          <Fold key={key} title={title} aside={aside} isOpen={isOpen} toggle={() => unfold(isOpen ? null : key)}>
            {body}
          </Fold>
        );
      })}
    </section>
  );
}

function Fold({
  title,
  aside,
  isOpen,
  toggle,
  children,
}: {
  readonly title: string;
  readonly aside: ReactNode;
  readonly isOpen: boolean;
  readonly toggle: () => void;
  readonly children: ReactNode;
}) {
  return (
    <>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={toggle}
        style={{
          flex: "none",
          minHeight: HEADER,
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: "5px 10px",
          border: "none",
          borderBottom: `1px solid ${RULE}`,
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
        <span style={{ flex: 1, minWidth: 0, display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: 8 }}>
          <span style={{ flexGrow: 1 }}>{title}</span>
          <span style={{ display: "flex", alignItems: "center", gap: 8 }}>{aside}</span>
        </span>
      </button>
      <div
        style={{
          flex: `${isOpen ? 1 : 0} 1 0px`,
          minHeight: 0,
          transition: "flex-grow 260ms ease",
          overflowY: "auto",
          position: "relative",
          background: "#fff",
        }}
      >
        {children}
      </div>
    </>
  );
}

function Quiet({ children }: { readonly children: ReactNode }) {
  return <span style={{ color: MUTED, fontWeight: 400, fontSize: 12 }}>{children}</span>;
}

function ErrorEntry({
  run,
  shown,
  chosen,
  open,
}: {
  readonly run: ViewedRun;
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
      <div style={{ opacity: status === "fixed" ? FIXED_OPACITY : 1 }}>{shown.text}</div>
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

function WorstEstimated({ run, goTo }: { readonly run: ViewedRun; readonly goTo: (standing: Standing) => void }) {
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
              onClick={() => goTo(standing)}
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

function ClipScores({ clip }: { readonly clip: ViewerClip }) {
  const cell = { padding: "3px 8px", borderBottom: "1px solid #f0f0f0" } as const;
  return (
    <table style={{ borderCollapse: "collapse", fontSize: 12, width: "100%", margin: "4px 0" }}>
      <tbody>
        {clip.metrics.map((metric) => (
          <tr key={metric.name}>
            <td style={cell} title={metric.meaning}>
              {metric.name}
            </td>
            <td style={cell}>{figuresSaid(metric)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
