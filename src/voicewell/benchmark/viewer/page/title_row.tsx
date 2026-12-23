// What heads the Viewer's columns: the run's verdict by status, which filters its Errors; and which run and Clip it is.
import { INK, MUTED, RULE, STATUS_COLOUR } from "./looks";
import { clipsByCondition, STATUSES, type Status } from "./run_shown";
import type { ViewerRun } from "./viewer_file";

// The run's verdict, a pill per status counting its Errors, each a filter of the Errors listed and marked.
export function StatusFilter({
  run,
  showing,
  setShowing,
}: {
  readonly run: ViewerRun;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  const countOf = (status: Status) => run.errors.filter((error) => error.status === status).length;
  const shown = STATUSES.filter((status) => (status === "found") === countOf("found") > 0);
  return (
    <div style={{ display: "flex", gap: 6, alignItems: "center", height: "100%" }}>
      {shown.map((status) => {
        const on = showing.has(status);
        const colour = STATUS_COLOUR[status];
        return (
          <button
            key={status}
            type="button"
            aria-pressed={on}
            title={on ? `Hide the ${status} Errors` : `Show the ${status} Errors`}
            onClick={() => {
              const next = new Set(showing);
              if (!next.delete(status)) {
                next.add(status);
              }
              setShowing(next);
            }}
            style={{
              flex: status === "still there" ? 1.6 : 1,
              height: 30,
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
              padding: "0 8px",
              borderRadius: 8,
              border: `1px solid ${on ? `${colour}55` : RULE}`,
              background: on ? `${colour}14` : "#fff",
              color: on ? INK : "#9ca3af",
              font: "inherit",
              fontSize: 13,
              cursor: "pointer",
              whiteSpace: "nowrap",
              transition: "background 150ms, border-color 150ms, color 150ms",
            }}
          >
            <span style={{ width: 8, height: 8, borderRadius: 4, background: on ? colour : "#d1d5db" }} />
            <b style={{ fontVariantNumeric: "tabular-nums" }}>{countOf(status)}</b>
            <span>{status === "found" ? "found, with no last run" : status}</span>
          </button>
        );
      })}
    </div>
  );
}

// The title, saying the run's benchmark, with the run, the last run it is compared with and its Config under it; its
// languages; and the picker of its Clips at the far end, the one named `place` picked; picking asks to `choose`.
export function TitleRow({
  run,
  place,
  choose,
}: {
  readonly run: ViewerRun;
  readonly place: string;
  readonly choose: (place: string) => void;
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
      <span style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 12, color: MUTED }}>
        {run.languages.map(({ name }) => name).join(" → ")}
      </span>
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: MUTED }}>
        Clip
        <ClipPicker run={run} place={place} choose={choose} />
      </span>
    </div>
  );
}

// The run's Clips to pick from, under their Condition, the one named `place` picked. Picking asks to `choose`.
function ClipPicker({
  run,
  place,
  choose,
}: {
  readonly run: ViewerRun;
  readonly place: string;
  readonly choose: (place: string) => void;
}) {
  return (
    <select
      aria-label="Clip"
      value={place}
      onChange={(event) => choose(event.target.value)}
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
