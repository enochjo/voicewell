import type { CSSProperties, ReactNode } from "react";
import type { Block, ClipTimeline, Row, SpotBlock } from "./clip_shown";
import { BAD, DRIFT, hatched, INK, LANE_LOOK } from "./looks";
import { type ColourOf, SaidWords, VoiceChip } from "./said";
import type { PlacedRow, PlacedRows } from "./timeline_rows";
import { type TimelineFrame, Z_ORDER } from "./timeline_view";

const LEAST_WIDTH_PX = 6;
const BARE_BELOW_PX = 46;
const GAP_AFTER_PX = 3;
const GAP_BELOW_PX = 4;
const PERCENT = 100;

export interface Picking {
  readonly selected: string | null;
  readonly pick: (key: string, at: number) => void;
}

interface BlockLook {
  readonly style: CSSProperties;
  readonly words: ReactNode;
  readonly title: string;
}

function Blocks<Kind extends Block>({
  row: { blocks, layers },
  place,
  frame,
  picking: { selected, pick },
  look,
}: {
  readonly row: Row<Kind>;
  readonly place: PlacedRow;
  readonly frame: TimelineFrame;
  readonly picking: Picking;
  readonly look: (block: Kind) => BlockLook;
}) {
  const height = place.height / layers;
  return blocks.filter(frame.seen).map((block) => {
    const width = Math.max(LEAST_WIDTH_PX, frame.widthOf(block) - GAP_AFTER_PX);
    const isSelected = selected === block.key;
    const { style, words, title } = look(block);
    const inside = width < BARE_BELOW_PX ? { padding: 0, words: null } : { padding: "3px 5px", words };
    return (
      <button
        type="button"
        key={block.key}
        title={title}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => pick(block.key, block.goTo)}
        style={{
          position: "absolute",
          left: frame.x(block.from),
          width,
          top: place.top + block.layer * height,
          height: height - GAP_BELOW_PX,
          boxSizing: "border-box",
          overflow: "hidden",
          textAlign: "left",
          display: "block",
          font: "inherit",
          fontSize: 13,
          lineHeight: "17px",
          padding: inside.padding,
          borderRadius: 5,
          cursor: "pointer",
          whiteSpace: "normal",
          outline: isSelected ? `3px solid ${INK}` : undefined,
          outlineOffset: 1,
          zIndex: isSelected ? Z_ORDER.selectedBlock : Z_ORDER.block,
          ...style,
        }}
      >
        {inside.words}
      </button>
    );
  });
}

interface RowsDrawn {
  readonly timeline: ClipTimeline;
  readonly rows: PlacedRows;
  readonly frame: TimelineFrame;
  readonly picking: Picking;
  readonly colourOf: ColourOf;
}

export function SaidAndShownRows({ timeline, rows, frame, picking, colourOf }: RowsDrawn) {
  return (
    <>
      <Blocks
        row={timeline.said}
        place={rows.said}
        frame={frame}
        picking={picking}
        look={({ speaker, words }) => ({
          style: { border: "none", borderLeft: `4px solid ${colourOf(speaker)}`, background: `${colourOf(speaker)}14` },
          words: (
            <>
              <b style={{ color: colourOf(speaker) }}>{speaker} </b>
              <SaidWords words={words} instead={false} />
            </>
          ),
          title: `${speaker} said this`,
        })}
      />
      <Blocks
        row={timeline.shown}
        place={rows.shown}
        frame={frame}
        picking={picking}
        look={({ voice, speaker, words, wait, mismatch }) => ({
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
        })}
      />
    </>
  );
}

export function InsideRows({ timeline, rows, frame, picking, colourOf }: RowsDrawn) {
  return (
    <>
      <Blocks
        row={timeline.heard}
        place={rows.heard}
        frame={frame}
        picking={picking}
        look={({ words }) => ({
          style: { border: `1px solid ${LANE_LOOK.Hearing.colour}`, background: "#eaf2fc" },
          words: <>“{words}”</>,
          title: "What the hearing model wrote",
        })}
      />
      <Blocks
        row={timeline.words}
        place={rows.words}
        frame={frame}
        picking={picking}
        look={({ candidates }) => ({
          style: { border: `1px solid ${LANE_LOOK.Hearing.colour}`, background: "#f5f9fe" },
          words: candidates[0]?.word ?? "–",
          title: `The word scorer's candidates here: ${candidates.map(candidateSaid).join(", ")}`,
        })}
      />
      <Blocks
        row={timeline.turnsGivenToVoices}
        place={rows.turnsGivenToVoices}
        frame={frame}
        picking={picking}
        look={({ voice, speaker, unsettled, givenToOther }) => ({
          style: {
            border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`,
            background: unsettled ? hatched(colourOf(speaker)) : `${colourOf(speaker)}22`,
            color: unsettled ? "#555" : colourOf(speaker),
            fontWeight: 700,
          },
          words: voice,
          title: "Which voice this speech was given",
        })}
      />
      <DriftFlags flags={timeline.driftFlags} place={rows.turnsGivenToVoices} frame={frame} picking={picking} />
    </>
  );
}

function candidateSaid({ word, chance, isShown }: SpotBlock["candidates"][number]): string {
  const said = word === null ? "nothing said here" : `“${word}”`;
  return `${said} ${Math.round(chance * PERCENT)}%${isShown ? " (shown)" : ""}`;
}

function DriftFlags({
  flags,
  place,
  frame,
  picking: { selected, pick },
}: {
  readonly flags: ClipTimeline["driftFlags"];
  readonly place: PlacedRow;
  readonly frame: TimelineFrame;
  readonly picking: Picking;
}) {
  return flags
    .filter(({ at }) => frame.seen({ from: at, to: at }))
    .map(({ key, at, soundsLike }) => (
      <button
        type="button"
        key={key}
        title={`Drift flagged: this Local speaker's turn sounded more like ${soundsLike} than its own voice. Only watched: nothing was moved.`}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => pick(key, at)}
        style={{
          position: "absolute",
          left: frame.x(at) - 1,
          top: place.top,
          height: place.height - GAP_BELOW_PX,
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
          outline: selected === key ? `3px solid ${INK}` : undefined,
          zIndex: Z_ORDER.driftFlag,
        }}
      >
        drift → {soundsLike}
      </button>
    ));
}
