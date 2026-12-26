import { useRef, useState } from "react";
import type { ClipTimeline } from "./clip_shown";
import { useDrag } from "./hooks/use_drag";
import { useSize } from "./hooks/use_size";
import { BAD, HEADED_PANEL } from "./looks";
import type { ColourOf } from "./said";
import { clock } from "./session_clock";
import { InsideRows, type Picking, SaidAndShownRows } from "./timeline_blocks";
import { type PlacedRows, ROW_GAP, rowsWithin } from "./timeline_rows";
import { TimelineToolbar } from "./timeline_toolbar";
import { FIRST_ZOOM, TIMELINE_LABELS, type TimelineFrame, timelineFrame, useGlide, Z_ORDER } from "./timeline_view";

const CLICKS_WITHIN_PX = 4;

export function Timeline({
  timeline,
  colourOf,
  now,
  playing,
  selected,
  select,
  scrub,
  picked,
}: {
  readonly timeline: ClipTimeline;
  readonly colourOf: ColourOf;
  readonly now: number;
  readonly playing: boolean;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
  readonly scrub: (at: number) => void;
  readonly picked: object | null;
}) {
  const [zoom, setZoom] = useState(FIRST_ZOOM);
  const [size, measured] = useSize({ width: 900, height: 500 });
  const { view, dontGlide } = useGlide(now, playing, picked);
  const frame = timelineFrame({ view, width: size.width, zoom });
  const dragged = useRef<boolean>(false);
  const { onPointerDown } = useDrag(CLICKS_WITHIN_PX, (down) => {
    dragged.current = false;
    return (to) => {
      dragged.current = true;
      dontGlide();
      scrub(Math.max(0, now - (to.clientX - down.clientX) / zoom.pxPerSecond));
    };
  });
  const picking: Picking = {
    selected,
    pick: (key, at) => {
      if (!dragged.current) {
        select(key, at);
      }
    },
  };
  const rows = rowsWithin(size.height);
  return (
    <section
      style={{
        ...HEADED_PANEL,
        flex: 1,
        minHeight: 0,
      }}
    >
      <TimelineToolbar secondsAcross={frame.across} zoom={zoom} setZoom={setZoom} />
      <div
        ref={measured}
        onPointerDown={onPointerDown}
        style={{ position: "relative", flex: 1, minHeight: 0, overflow: "hidden", cursor: "grab", userSelect: "none" }}
      >
        <TimeMarks frame={frame} />
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: rows.heard.top - ROW_GAP / 2,
            borderTop: "1px dashed #ccc",
          }}
        />
        <SaidAndShownRows timeline={timeline} rows={rows} frame={frame} picking={picking} colourOf={colourOf} />
        <InsideRows timeline={timeline} rows={rows} frame={frame} picking={picking} colourOf={colourOf} />
        <RowLabels rows={rows} />
        <div
          style={{
            position: "absolute",
            left: frame.x(now) - 1,
            top: 0,
            bottom: 0,
            width: 2,
            background: BAD,
            zIndex: Z_ORDER.now,
            pointerEvents: "none",
          }}
        />
      </div>
    </section>
  );
}

function TimeMarks({ frame }: { readonly frame: TimelineFrame }) {
  return frame.marks.map((mark) => (
    <span
      key={mark}
      style={{
        position: "absolute",
        left: frame.x(mark),
        top: 0,
        bottom: 0,
        borderLeft: "1px solid #f0f0f0",
        fontSize: 10,
        color: "#999",
        paddingLeft: 2,
      }}
    >
      {clock(mark)}
    </span>
  ));
}

function RowLabels({ rows }: { readonly rows: PlacedRows }) {
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        bottom: 0,
        width: TIMELINE_LABELS,
        background: "#fff",
        borderRight: "1px solid #eee",
        zIndex: Z_ORDER.labels,
      }}
    >
      {Object.values(rows).map((row) => (
        <div
          key={row.name}
          style={{
            position: "absolute",
            top: row.top,
            left: 8,
            right: 6,
            fontSize: 13,
            fontWeight: 700,
            color: row.colour,
          }}
        >
          {row.name}
          <div style={{ fontWeight: 400, fontSize: 11, color: "#888", lineHeight: 1.3 }}>{row.sub}</div>
        </div>
      ))}
    </div>
  );
}
