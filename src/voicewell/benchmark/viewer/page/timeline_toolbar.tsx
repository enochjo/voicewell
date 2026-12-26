import { BAD, CONTROL, DRIFT, hatched } from "./looks";
import { UNSETTLED } from "./said";
import { type Zoom, zoomedIn, zoomedOut } from "./timeline_view";
import { errorKinds } from "./viewer_file";

const TIMELINE_KEY = (
  <span
    style={{ display: "inline-flex", gap: 14, fontSize: 12, color: "#555", alignItems: "center", flexWrap: "wrap" }}
  >
    {[errorKinds.deletion, errorKinds.substitution, errorKinds.speaker_confusion].map(({ name, word }) => (
      <span key={name} style={word.style}>
        {name.toLowerCase()}
      </span>
    ))}
    <span style={{ border: `2px solid ${BAD}`, borderRadius: 3, padding: "0 3px" }}>given to someone else's voice</span>
    <span
      style={{ background: hatched(UNSETTLED), border: `1px solid ${UNSETTLED}`, borderRadius: 3, padding: "0 3px" }}
    >
      voice not settled yet
    </span>
    <span style={{ borderLeft: `3px solid ${DRIFT}`, color: DRIFT, fontWeight: 700, paddingLeft: 3 }}>drift</span>
  </span>
);

export function TimelineToolbar({
  secondsAcross,
  zoom,
  setZoom,
}: {
  readonly secondsAcross: number;
  readonly zoom: Zoom;
  readonly setZoom: (zoom: Zoom) => void;
}) {
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        padding: "6px 8px",
        borderBottom: "1px solid #eee",
        flexWrap: "wrap",
      }}
    >
      <button
        type="button"
        title="Zoom out"
        onClick={() => setZoom(zoomedOut(zoom))}
        style={{ ...CONTROL, height: 26 }}
      >
        −
      </button>
      <button type="button" title="Zoom in" onClick={() => setZoom(zoomedIn(zoom))} style={{ ...CONTROL, height: 26 }}>
        +
      </button>
      <span style={{ fontSize: 12, color: "#666", width: 96 }}>{Math.round(secondsAcross)} s across</span>
      <span style={{ fontSize: 12, color: "#888" }}>Click anything to go there · drag to look around ·</span>
      {TIMELINE_KEY}
    </div>
  );
}
