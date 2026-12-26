import { type ReactNode, useRef, useState } from "react";
import type { Block, ClipTimeline, Row, SpotBlock } from "./clip_shown";
import { useDrag } from "./hooks/use_drag";
import { useSize } from "./hooks/use_size";
import { BAD, CONTROL, HEADED_PANEL, INK, LANE_LOOK } from "./looks";
import { SaidWords, UNSETTLED, VoiceChip } from "./said";
import { clock } from "./session_clock";
import { type PlacedRow, ROW_GAP, rowsWithin } from "./timeline_rows";
import { FIRST_ZOOM, TIMELINE_LABELS, timelineFrame, useGlide, ZOOMS } from "./timeline_view";
import { errorKinds } from "./viewer_file";

const DRIFT = "#e67e22";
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

function candidateSaid({ word, chance, isShown }: SpotBlock["candidates"][number]): string {
  return `${word === null ? "nothing said here" : `“${word}”`} ${Math.round(chance * 100)}%${isShown ? " (shown)" : ""}`;
}

function hatched(colour: string): string {
  return `repeating-linear-gradient(45deg, #fff 0 4px, ${colour}44 4px 8px)`;
}

const BARE_BELOW = 46;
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
  readonly colourOf: (speaker: string | undefined) => string;
  readonly now: number;
  readonly playing: boolean;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
  readonly scrub: (at: number) => void;
  readonly picked: object | null;
}) {
  const [pxPerSecond, setPxPerSecond] = useState(FIRST_ZOOM);
  const [size, measured] = useSize({ width: 900, height: 500 });
  const { view, dontGlide } = useGlide(now, playing, picked);
  const frame = timelineFrame(view, size.width, pxPerSecond);
  const dragged = useRef(false);
  const { onPointerDown } = useDrag(CLICKS_WITHIN_PX, (down) => {
    dragged.current = false;
    return (to) => {
      dragged.current = true;
      dontGlide();
      scrub(Math.max(0, now - (to.clientX - down.clientX) / pxPerSecond));
    };
  });
  const rows = rowsWithin(size.height);
  const drawn = <Kind extends Block>(
    row: PlacedRow,
    { blocks, layers }: Row<Kind>,
    look: (block: Kind) => { readonly style: React.CSSProperties; readonly words: ReactNode; readonly title: string },
  ) =>
    blocks.filter(frame.seen).map((block) => {
      const height = row.height / layers;
      const width = Math.max(6, (block.to - block.from) * pxPerSecond - 3);
      const isSelected = selected === block.key;
      const { style, words, title } = look(block);
      return (
        <button
          type="button"
          key={block.key}
          title={title}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            if (!dragged.current) {
              select(block.key, block.goTo);
            }
          }}
          style={{
            position: "absolute",
            left: frame.x(block.from),
            width,
            top: row.top + block.layer * height,
            height: height - 4,
            boxSizing: "border-box",
            overflow: "hidden",
            textAlign: "left",
            display: "block",
            font: "inherit",
            fontSize: 13,
            lineHeight: "17px",
            padding: width < BARE_BELOW ? 0 : "3px 5px",
            borderRadius: 5,
            cursor: "pointer",
            whiteSpace: "normal",
            outline: isSelected ? `3px solid ${INK}` : undefined,
            outlineOffset: 1,
            zIndex: isSelected ? 3 : 1,
            ...style,
          }}
        >
          {width < BARE_BELOW ? null : words}
        </button>
      );
    });
  return (
    <section
      style={{
        ...HEADED_PANEL,
        flex: 1,
        minHeight: 0,
      }}
    >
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
          onClick={() => setPxPerSecond(ZOOMS.findLast((zoom) => zoom < pxPerSecond) ?? pxPerSecond)}
          style={{ ...CONTROL, height: 26 }}
        >
          −
        </button>
        <button
          type="button"
          title="Zoom in"
          onClick={() => setPxPerSecond(ZOOMS.find((zoom) => zoom > pxPerSecond) ?? pxPerSecond)}
          style={{ ...CONTROL, height: 26 }}
        >
          +
        </button>
        <span style={{ fontSize: 12, color: "#666", width: 96 }}>{Math.round(frame.across)} s across</span>
        <span style={{ fontSize: 12, color: "#888" }}>Click anything to go there · drag to look around ·</span>
        {TIMELINE_KEY}
      </div>
      <div
        ref={measured}
        onPointerDown={onPointerDown}
        style={{ position: "relative", flex: 1, minHeight: 0, overflow: "hidden", cursor: "grab", userSelect: "none" }}
      >
        {frame.marks.map((mark) => (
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
        ))}
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: rows.heard.top - ROW_GAP / 2,
            borderTop: "1px dashed #ccc",
          }}
        />
        {drawn(rows.said, timeline.said, ({ speaker, words }) => ({
          style: { border: "none", borderLeft: `4px solid ${colourOf(speaker)}`, background: `${colourOf(speaker)}14` },
          words: (
            <>
              <b style={{ color: colourOf(speaker) }}>{speaker} </b>
              <SaidWords words={words} instead={false} />
            </>
          ),
          title: `${speaker} said this`,
        }))}
        {drawn(rows.shown, timeline.shown, ({ voice, speaker, words, wait, mismatch }) => ({
          style: {
            border: mismatch === null ? `1px solid ${colourOf(speaker)}` : `2px solid ${BAD}`,
            background: "#fff",
          },
          words: (
            <>
              <VoiceChip voice={voice} colour={colourOf(speaker)} />
              {words}
            </>
          ),
          title: `A Saved line: ${wait.text}`,
        }))}
        {drawn(rows.heard, timeline.heard, ({ words }) => ({
          style: { border: `1px solid ${LANE_LOOK.Hearing.colour}`, background: "#eaf2fc" },
          words: <>“{words}”</>,
          title: "What the hearing model wrote",
        }))}
        {drawn(rows.words, timeline.words, ({ candidates }) => ({
          style: { border: `1px solid ${LANE_LOOK.Hearing.colour}`, background: "#f5f9fe" },
          words: candidates[0]?.word ?? "–",
          title: `The word scorer's candidates here: ${candidates.map(candidateSaid).join(", ")}`,
        }))}
        {drawn(rows.turnsGivenToVoices, timeline.turnsGivenToVoices, ({ voice, speaker, unsettled, givenToOther }) => ({
          style: {
            border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`,
            background: unsettled ? hatched(colourOf(speaker)) : `${colourOf(speaker)}22`,
            color: unsettled ? "#555" : colourOf(speaker),
            fontWeight: 700,
          },
          words: voice,
          title: "Which voice this speech was given",
        }))}
        {timeline.driftFlags
          .filter((flag) => frame.seen({ from: flag.at, to: flag.at }))
          .map((flag) => (
            <button
              type="button"
              key={flag.key}
              title={`Drift flagged: this Local speaker's turn sounded more like ${flag.soundsLike} than its own voice. Only watched: nothing was moved.`}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (!dragged.current) {
                  select(flag.key, flag.at);
                }
              }}
              style={{
                position: "absolute",
                left: frame.x(flag.at) - 1,
                top: rows.turnsGivenToVoices.top,
                height: rows.turnsGivenToVoices.height - 4,
                padding: "0 0 0 3px",
                border: "none",
                borderLeft: `3px solid ${DRIFT}`,
                background: "transparent",
                color: DRIFT,
                font: "inherit",
                fontSize: 11,
                fontWeight: 700,
                textAlign: "left",
                whiteSpace: "nowrap",
                cursor: "pointer",
                outline: selected === flag.key ? `3px solid ${INK}` : undefined,
                zIndex: 2,
              }}
            >
              drift → {flag.soundsLike}
            </button>
          ))}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            bottom: 0,
            width: TIMELINE_LABELS,
            background: "#fff",
            borderRight: "1px solid #eee",
            zIndex: 5,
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
        <div
          style={{
            position: "absolute",
            left: frame.x(now) - 1,
            top: 0,
            bottom: 0,
            width: 2,
            background: BAD,
            zIndex: 4,
            pointerEvents: "none",
          }}
        />
      </div>
    </section>
  );
}
