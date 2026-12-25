import { type ReactNode, useState } from "react";
import { useWindowHeight } from "./hooks/use_window_height";
import { INK, PHONE } from "./looks";

const TITLE_ROW = 44;
const UNDER_TITLE = 10;
const HANDLE = 14;
const UNDER_THE_PHONE = 200;
const COLUMNS = {
  left: { first: 290, least: 180, most: 600 },
  phone: { first: 290, least: 180 },
  currentTime: { first: 360, least: 240, most: 800 },
};

type Column = keyof typeof COLUMNS;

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
  const height = Math.max(660, useWindowHeight() - 16) - TITLE_ROW - UNDER_TITLE;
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
  const undragged = hovered ? "#94a3b8" : "#d1d5db";
  const grip = dragging ? "#64748b" : undragged;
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
