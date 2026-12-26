import { INK, MUTED, RULE, STATUS_COLOUR } from "./looks";
import { clipsByCondition, type Status, statusesOf } from "./run_shown";
import type { ViewedClip, ViewedRun } from "./viewed_run";

const STATUS_BUTTON: Readonly<Record<Status, { readonly said: string; readonly flex: number }>> = {
  new: { said: "new", flex: 1 },
  "still there": { said: "still there", flex: 1.6 },
  fixed: { said: "fixed", flex: 1 },
  found: { said: "found, with no last run", flex: 1 },
};

export function StatusFilter({
  run,
  showing,
  setShowing,
}: {
  readonly run: ViewedRun;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  const toggle = (status: Status) => {
    const next = new Set(showing);
    if (!next.delete(status)) {
      next.add(status);
    }
    setShowing(next);
  };
  return (
    <div style={{ display: "flex", gap: 6, alignItems: "center", height: "100%" }}>
      {statusesOf(run).map((status) => (
        <StatusButton
          key={status}
          status={status}
          count={run.errors.filter((error) => error.status === status).length}
          on={showing.has(status)}
          toggle={() => toggle(status)}
        />
      ))}
    </div>
  );
}

function StatusButton({
  status,
  count,
  on,
  toggle,
}: {
  readonly status: Status;
  readonly count: number;
  readonly on: boolean;
  readonly toggle: () => void;
}) {
  const { said, flex } = STATUS_BUTTON[status];
  const colour = STATUS_COLOUR[status];
  const look = on
    ? { edge: `${colour}55`, background: `${colour}14`, words: INK, dot: colour }
    : { edge: RULE, background: "#fff", words: "#9ca3af", dot: "#d1d5db" };
  return (
    <button
      type="button"
      aria-pressed={on}
      title={on ? `Hide the ${status} Errors` : `Show the ${status} Errors`}
      onClick={toggle}
      style={{
        flex,
        height: 30,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 6,
        padding: "0 8px",
        borderRadius: 8,
        border: `1px solid ${look.edge}`,
        background: look.background,
        color: look.words,
        font: "inherit",
        fontSize: 13,
        cursor: "pointer",
        whiteSpace: "nowrap",
        transition: "background 150ms, border-color 150ms, color 150ms",
      }}
    >
      <span style={{ width: 8, height: 8, borderRadius: 4, background: look.dot }} />
      <b style={{ fontVariantNumeric: "tabular-nums" }}>{count}</b>
      <span>{said}</span>
    </button>
  );
}

export function TitleRow({
  run,
  clip,
  choose,
}: {
  readonly run: ViewedRun;
  readonly clip: ViewedClip;
  readonly choose: (clip: ViewedClip) => void;
}) {
  const benchmark = `${run.benchmark.charAt(0).toUpperCase()}${run.benchmark.slice(1)}`;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 16, height: "100%", minWidth: 0 }}>
      <div style={{ minWidth: 0 }}>
        <h1 style={{ margin: 0, fontSize: 19, fontWeight: 700, color: INK, lineHeight: 1.15 }}>
          What went wrong <span style={{ color: MUTED, fontWeight: 500 }}>{`in ${benchmark}`}</span>
        </h1>
        <div style={{ color: MUTED, fontSize: 12, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {`Run ${run.run} · ${run.compared_with} ${run.config}`}
        </div>
      </div>
      <span style={{ flex: 1 }} />
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: MUTED }}>
        Clip
        <ClipPicker run={run} clip={clip} choose={choose} />
      </span>
    </div>
  );
}

function ClipPicker({
  run,
  clip,
  choose,
}: {
  readonly run: ViewedRun;
  readonly clip: ViewedClip;
  readonly choose: (clip: ViewedClip) => void;
}) {
  return (
    <select
      aria-label="Clip"
      value={clip.name}
      onChange={(event) => {
        const chosen = run.clips.find(({ name }) => name === event.target.value);
        if (chosen !== undefined) {
          choose(chosen);
        }
      }}
      style={{
        appearance: "none",
        height: 32,
        minWidth: 220,
        padding: "0 30px 0 12px",
        borderRadius: 8,
        border: `1px solid ${RULE}`,
        background: `#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%236b7280' stroke-width='1.5' fill='none'/%3E%3C/svg%3E") no-repeat right 11px center`,
        color: INK,
        font: "inherit",
        fontSize: 14,
        fontWeight: 600,
        cursor: "pointer",
      }}
    >
      {clipsByCondition(run).map(({ condition, clips }) => (
        <optgroup key={condition} label={condition}>
          {clips.map(({ name }) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}
