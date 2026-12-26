import { useState } from "react";
import { useDrag } from "./hooks/use_drag";
import { INK, MUTED, RULE, STATUS_COLOUR } from "./looks";
import type { ShownError } from "./run_shown";
import { clock, sessionAt } from "./session_clock";
import { errorKinds, type ViewerPhone } from "./viewer_file";

const TRACK_Y = 26;
const UNDER_TRACK = 6;
const PERCENT = 100;
const Z_ORDER = { tick: 2, litTick: 3, thumb: 4, card: 20 };

const partOfWhole = (part: number) => Math.max(0, Math.min(1, part));

export function Scrubber({
  now,
  end,
  errors,
  opened,
  open,
  seek,
  phone,
}: {
  readonly now: number;
  readonly end: number;
  readonly errors: readonly ShownError[];
  readonly opened: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly seek: (at: number) => void;
  readonly phone: ViewerPhone;
}) {
  const [hovered, setHovered] = useState<ShownError | null>(null);
  const [pointedAt, setPointedAt] = useState<number | null>(null);
  const percentAt = (at: number) => partOfWhole(at / Math.max(end, 1)) * PERCENT;
  const timeUnder = (track: HTMLElement, { clientX }: { readonly clientX: number }) => {
    const box = track.getBoundingClientRect();
    return partOfWhole((clientX - box.left) / box.width) * end;
  };
  const { dragging, onPointerDown } = useDrag(0, (down) => {
    const track = down.currentTarget;
    seek(timeUnder(track, down));
    return (to) => seek(timeUnder(track, to));
  });
  return (
    <div
      role="slider"
      aria-label="Time"
      aria-valuemin={0}
      aria-valuemax={end}
      aria-valuenow={now}
      aria-valuetext={clock(now)}
      tabIndex={0}
      onKeyDown={(event) => {
        const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (by !== undefined) {
          event.preventDefault();
          seek(Math.max(0, Math.min(end, now + by)));
        }
      }}
      onPointerDown={(event) => {
        if (!(event.target instanceof Element) || event.target.closest("[data-tick]") === null) {
          onPointerDown(event);
        }
      }}
      onMouseMove={(event) => setPointedAt(timeUnder(event.currentTarget, event))}
      onPointerLeave={() => setPointedAt(null)}
      style={{
        position: "relative",
        flex: 1,
        minWidth: 120,
        height: 40,
        cursor: "pointer",
        outline: "none",
        touchAction: "none",
      }}
    >
      <Track now={now} phone={phone} percentAt={percentAt} />
      {errors.map((shown) => (
        <ErrorTick
          key={`${shown.error.error} ${shown.error.status} ${shown.error.at} ${shown.error.said}`}
          shown={shown}
          percent={percentAt(shown.error.at)}
          isOpened={opened?.error === shown.error}
          isHovered={hovered?.error === shown.error}
          hover={setHovered}
          open={open}
        />
      ))}
      <Thumb percent={percentAt(now)} dragging={dragging} />
      {pointedAt === null || hovered !== null ? null : <PointedTime at={pointedAt} percent={percentAt(pointedAt)} />}
      {hovered === null ? null : <ErrorCard shown={hovered} percent={percentAt(hovered.error.at)} />}
    </div>
  );
}

function Track({
  now,
  phone,
  percentAt,
}: {
  readonly now: number;
  readonly phone: ViewerPhone;
  readonly percentAt: (at: number) => number;
}) {
  const tap = sessionAt(phone, 0);
  const starts = now < tap ? ` · starts in ${Math.ceil(tap - now)} s` : "";
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        top: TRACK_Y - 2,
        height: 4,
        borderRadius: 2,
        background: RULE,
        overflow: "hidden",
      }}
    >
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${percentAt(now)}%`, background: INK }} />
      {percentAt(tap) === 0 ? null : (
        <div
          title={`No audio before ${clock(tap)}: ${phone.name} hadn't started recording${starts}`}
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            bottom: 0,
            width: `${percentAt(tap)}%`,
            background: "repeating-linear-gradient(45deg, #d1d5db 0 3px, #f3f4f6 3px 6px)",
          }}
        />
      )}
    </div>
  );
}

const TICK = {
  lit: { zIndex: Z_ORDER.litTick, left: 2.5, width: 4, height: 16 },
  unlit: { zIndex: Z_ORDER.tick, left: 3.5, width: 2, height: 11 },
};

function ErrorTick({
  shown,
  percent,
  isOpened,
  isHovered,
  hover,
  open,
}: {
  readonly shown: ShownError;
  readonly percent: number;
  readonly isOpened: boolean;
  readonly isHovered: boolean;
  readonly hover: (error: ShownError | null) => void;
  readonly open: (error: ShownError) => void;
}) {
  const { zIndex, ...size } = TICK[isOpened || isHovered ? "lit" : "unlit"];
  const colour = STATUS_COLOUR[shown.error.status];
  return (
    <button
      type="button"
      data-tick=""
      aria-label={`${shown.error.status} ${errorKinds[shown.error.error].name} at ${clock(shown.error.at)}`}
      onPointerEnter={() => hover(shown)}
      onPointerLeave={() => hover(null)}
      onMouseDown={(event) => event.preventDefault()}
      onClick={() => open(shown)}
      style={{
        padding: 0,
        border: "none",
        background: "transparent",
        position: "absolute",
        left: `${percent}%`,
        top: 4,
        width: 9,
        height: 16,
        marginLeft: -4.5,
        cursor: "pointer",
        zIndex,
      }}
    >
      <span
        style={{
          position: "absolute",
          bottom: 0,
          ...size,
          borderRadius: 2,
          background: colour,
          boxShadow: isOpened ? `0 0 0 2px #fff, 0 0 0 3.5px ${colour}` : undefined,
          transition: "height 120ms, width 120ms",
        }}
      />
    </button>
  );
}

const THUMB = { held: { width: 16, height: 16 }, resting: { width: 13, height: 13 } };

function Thumb({ percent, dragging }: { readonly percent: number; readonly dragging: boolean }) {
  return (
    <div
      style={{
        position: "absolute",
        left: `${percent}%`,
        top: TRACK_Y,
        ...THUMB[dragging ? "held" : "resting"],
        transform: "translate(-50%, -50%)",
        borderRadius: "50%",
        background: "#fff",
        border: `2px solid ${INK}`,
        boxSizing: "border-box",
        boxShadow: "0 1px 3px #0003",
        pointerEvents: "none",
        zIndex: Z_ORDER.thumb,
        transition: "width 100ms, height 100ms",
      }}
    />
  );
}

function PointedTime({ at, percent }: { readonly at: number; readonly percent: number }) {
  return (
    <span
      style={{
        position: "absolute",
        left: `${percent}%`,
        top: TRACK_Y + UNDER_TRACK,
        transform: "translateX(-50%)",
        fontSize: 10,
        color: MUTED,
        fontVariantNumeric: "tabular-nums",
        pointerEvents: "none",
      }}
    >
      {clock(at)}
    </span>
  );
}

const NEAR_LEFT_PERCENT = 25;
const NEAR_RIGHT_PERCENT = 75;

function shiftWithinPage(percent: number): string {
  if (percent > NEAR_RIGHT_PERCENT) {
    return "-92%";
  }
  return percent < NEAR_LEFT_PERCENT ? "-8%" : "-50%";
}

function ErrorCard({ shown: { error, text }, percent }: { readonly shown: ShownError; readonly percent: number }) {
  return (
    <div
      style={{
        position: "absolute",
        left: `${percent}%`,
        bottom: "calc(100% + 2px)",
        transform: `translateX(${shiftWithinPage(percent)})`,
        width: 260,
        padding: "8px 10px",
        borderRadius: 8,
        background: INK,
        color: "#fff",
        fontSize: 12,
        boxShadow: "0 8px 24px #0004",
        zIndex: Z_ORDER.card,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          fontSize: 10,
          fontWeight: 700,
          letterSpacing: 0.5,
          color: error.status === "still there" ? "#cbd5e1" : STATUS_COLOUR[error.status],
        }}
      >
        {error.status.toUpperCase()} · {errorKinds[error.error].name.toUpperCase()} · {clock(error.at)}
      </div>
      <div style={{ marginTop: 3 }}>{text}</div>
      <div style={{ opacity: 0.55, marginTop: 4, fontSize: 11 }}>Click to open</div>
    </div>
  );
}
