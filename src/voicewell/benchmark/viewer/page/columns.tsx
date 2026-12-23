// The Viewer's columns: the left column, the phone and the current-time panel, each resized by the handle beside it, and
// what fills the rest, under a row that heads them.
import { type ReactNode, useEffect, useState } from "react";
import { INK } from "./looks";

// The title row's height, in px, and the gap under it.
const TITLE_ROW = 44;
const UNDER_TITLE = 10;
// A handle's column, in px: room for its grip and to catch the pointer.
const HANDLE = 14;
// The iPhone 14 Pro's screen, in points, whose shape the phone keeps at any width.
const PHONE = { width: 393, height: 852 };
// The room kept under the phone for its picker and Who is who, in px. Guessed.
const UNDER_THE_PHONE = 200;
// Each column's width, in px, at first, and the least and most it can be dragged to; the phone's most is as wide as the
// columns' height lets it be. Guessed.
const COLUMNS = {
  left: { first: 290, least: 180, most: 600 },
  phone: { first: 290, least: 180 },
  currentTime: { first: 360, least: 240, most: 800 },
};

type Column = keyof typeof COLUMNS;

// The columns' height, in px: the window's, less the title row's, but never so short the phone can't be read.
function columnsHeight(): number {
  return Math.max(660, window.innerHeight - 16) - TITLE_ROW - UNDER_TITLE;
}

// The columns under the status `filter` and the `title` row: `left`; `phone`, drawn at its width; `main`, taking the
// rest; and `currentTime`. A handle's double-click sets its column back.
export function Columns({
  filter,
  title,
  left,
  phone,
  main,
  currentTime,
}: {
  readonly filter: ReactNode;
  readonly title: ReactNode;
  readonly left: ReactNode;
  readonly phone: (width: number) => ReactNode;
  readonly main: ReactNode;
  readonly currentTime: ReactNode;
}) {
  const [height, setHeight] = useState(columnsHeight);
  useEffect(() => {
    const resized = () => setHeight(columnsHeight());
    window.addEventListener("resize", resized);
    return () => window.removeEventListener("resize", resized);
  }, []);
  const [dragged, setDragged] = useState<Readonly<Partial<Record<Column, number>>>>({});
  const width = (column: Column, most: number) =>
    Math.max(COLUMNS[column].least, Math.min(most, dragged[column] ?? COLUMNS[column].first));
  const phoneWidth = width("phone", Math.round(((height - UNDER_THE_PHONE) * PHONE.width) / PHONE.height));
  const leftWidth = width("left", COLUMNS.left.most);
  const currentTimeWidth = width("currentTime", COLUMNS.currentTime.most);
  const resize = (column: Column) => (to: number | undefined) =>
    setDragged(({ [column]: _, ...others }) => (to === undefined ? others : { ...others, [column]: to }));
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `${leftWidth}px ${HANDLE}px ${phoneWidth}px ${HANDLE}px minmax(0, 1fr) ${HANDLE}px ${currentTimeWidth}px`,
        gridTemplateRows: `${TITLE_ROW}px ${height}px`,
        rowGap: UNDER_TITLE,
        color: INK,
      }}
    >
      {filter}
      <div style={{ gridColumn: "3 / -1", minWidth: 0, paddingLeft: 4 }}>{title}</div>
      {left}
      <ResizeBar title="Drag to resize the left column" column="left" resize={resize("left")} />
      <div style={{ display: "flex", flexDirection: "column", gap: 10, minHeight: 0 }}>{phone(phoneWidth)}</div>
      <ResizeBar
        title="Drag to resize the phone (it keeps iPhone 14 Pro's shape)"
        column="left"
        resize={resize("phone")}
      />
      <section style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0, minHeight: 0 }}>{main}</section>
      <ResizeBar title="Drag to resize the current-time panel" column="right" resize={resize("currentTime")} />
      {currentTime}
    </div>
  );
}

// A handle beside the column on its left or right, as `column` says: dragging it asks to `resize` that column from its
// width as shown, and a double-click asks for undefined, its first width.
function ResizeBar({
  title,
  column,
  resize,
}: {
  readonly title: string;
  readonly column: "left" | "right";
  readonly resize: (width: number | undefined) => void;
}) {
  const [dragging, setDragging] = useState(false);
  const [hovered, setHovered] = useState(false);
  const grip = dragging ? "#64748b" : hovered ? "#94a3b8" : "#d1d5db";
  const line = dragging ? "#64748b" : "#cbd5e1";
  return (
    <hr
      title={`${title} · double-click to reset`}
      aria-orientation="vertical"
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onPointerDown={(down) => {
        down.preventDefault();
        const bar = down.currentTarget;
        const resized = column === "left" ? bar.previousElementSibling : bar.nextElementSibling;
        const start = resized?.getBoundingClientRect().width ?? 0;
        // A column right of the handle grows as the handle is dragged left.
        const sign = column === "left" ? 1 : -1;
        bar.setPointerCapture(down.pointerId);
        setDragging(true);
        const move = (event: PointerEvent) => resize(start + sign * (event.clientX - down.clientX));
        bar.addEventListener("pointermove", move);
        bar.addEventListener(
          "pointerup",
          () => {
            bar.removeEventListener("pointermove", move);
            setDragging(false);
          },
          { once: true },
        );
      }}
      onDoubleClick={() => resize(undefined)}
      style={{
        height: "100%",
        width: "100%",
        margin: 0,
        border: "none",
        cursor: "col-resize",
        touchAction: "none",
        // The grip, a short pill in the middle; and, hovered or dragged, a line the column's height behind it.
        background: [
          `url("data:image/svg+xml,${encodeURIComponent(
            `<svg xmlns='http://www.w3.org/2000/svg' width='10' height='40'><rect x='1' y='1' width='8' height='38' rx='4' fill='#fff'/><rect x='2' y='2' width='6' height='36' rx='3' fill='${grip}'/></svg>`,
          )}") center / 10px 40px no-repeat`,
          dragging || hovered ? `linear-gradient(${line}, ${line}) center / 2px 100% no-repeat` : "",
        ]
          .filter((layer) => layer !== "")
          .join(", "),
      }}
    />
  );
}
