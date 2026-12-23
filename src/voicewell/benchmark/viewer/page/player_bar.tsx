// The player bar over the timeline: play, the time, the scrubber with a marker for each Error, and stepping through them.
import { useState } from "react";
import { INK, MUTED, RULE, STATUS_COLOUR } from "./looks";
import type { Player } from "./player";
import { hop, type ShownError } from "./run_shown";
import { clock, sessionAt } from "./session_clock";
import { Stepper } from "./stepper";
import type { ViewerPhone } from "./viewer_file";

// Play or Pause, round; the space bar does the same.
function PlayButton({ playing, toggle }: { readonly playing: boolean; readonly toggle: () => void }) {
  return (
    <button
      type="button"
      onClick={toggle}
      title={playing ? "Pause (space)" : "Play (space)"}
      aria-label={playing ? "Pause" : "Play"}
      style={{
        width: 34,
        height: 34,
        flex: "none",
        // A button's own padding would push the icon off the middle.
        padding: 0,
        borderRadius: "50%",
        border: "none",
        background: INK,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
      }}
    >
      <Icon shape={playing ? "pause" : "play"} colour="#fff" />
    </button>
  );
}

// Play and Pause drawn at one size, which text arrows aren't. Play's triangle sits a little right of the box's middle,
// so its weight looks centred.
function Icon({ shape, colour }: { readonly shape: "play" | "pause"; readonly colour: string }) {
  const drawn = { play: "M2.5 0 L10.5 6 L2.5 12 Z", pause: "M1.5 0 H4.5 V12 H1.5 Z M7.5 0 H10.5 V12 H7.5 Z" };
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" style={{ display: "block" }}>
      <path d={drawn[shape]} fill={colour} />
    </svg>
  );
}

// Play, the time, the scrubber and stepping through the `errors` in the Clip playing, in one row, the one `opened` marked;
// the scrubber is hatched before the tap of `phone`, whose Recording plays.
export function PlayerBar({
  errors,
  opened,
  open,
  player,
  phone,
}: {
  readonly errors: readonly ShownError[];
  readonly opened: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly player: Player;
  readonly phone: ViewerPhone;
}) {
  const previous = hop(errors, opened, player.moment, -1);
  const next = hop(errors, opened, player.moment, 1);
  const place = errors.findIndex(({ error }) => error === opened?.error);
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 14,
        flex: "none",
        height: 48,
        padding: "0 12px",
        border: `1px solid ${RULE}`,
        borderRadius: 10,
        background: "#fff",
      }}
    >
      <PlayButton playing={player.playing} toggle={player.toggle} />
      <span style={{ fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", fontSize: 13 }}>
        <b style={{ color: INK }}>{clock(player.moment)}</b>
        <span style={{ color: "#9ca3af" }}> / {clock(player.end)}</span>
      </span>
      <Scrubber
        now={player.moment}
        end={player.end}
        errors={errors}
        opened={opened}
        open={open}
        seek={player.seek}
        phone={phone}
      />
      <Stepper
        noun="Error"
        previous={previous === undefined ? null : () => open(previous)}
        next={next === undefined ? null : () => open(next)}
      >
        <span
          style={{
            fontSize: 12,
            color: MUTED,
            padding: "0 4px",
            minWidth: 64,
            textAlign: "center",
            fontVariantNumeric: "tabular-nums",
            whiteSpace: "nowrap",
          }}
        >
          {place < 0 ? `${errors.length} Errors` : `Error ${place + 1} of ${errors.length}`}
        </span>
      </Stepper>
    </div>
  );
}

// Where the scrubber's track runs, in px from its top.
const TRACK_Y = 26;

// The percentage of a slider to `end` a moment `at` falls, held to the slider.
function shareOf(at: number, end: number): number {
  return Math.max(0, Math.min(1, at / Math.max(end, 1))) * 100;
}

// What the track before `phone`'s tap, at the session's moment `tap`, says at `now`.
function silenceSaid(phone: ViewerPhone, tap: number, now: number): string {
  const starts = now < tap ? ` · starts in ${Math.ceil(tap - now)} s` : "";
  return `No audio before ${clock(tap)}: ${phone.name} hadn't started recording${starts}`;
}

// The scrubber over the session to its `end` at `now`, hatched before `phone`'s tap, a marker for each of `errors` above
// it, the one `opened` marked. Dragging asks to `seek`; a marker hovered says its Error, and clicked asks to `open` it.
function Scrubber({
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
  const [dragging, setDragging] = useState(false);
  const [pointedAt, setPointedAt] = useState<number | null>(null);
  const share = shareOf(now, end);
  const tap = sessionAt(phone, 0);
  const tapShare = shareOf(tap, end);
  const hoveredShare = shareOf(hovered?.at ?? 0, end);
  const at = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    return Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * end;
  };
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
        // A marker's own click opens its Error.
        if ((event.target as HTMLElement).closest("[data-tick]") !== null) {
          return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        setDragging(true);
        seek(at(event));
      }}
      onPointerMove={(event) => {
        if (dragging) {
          seek(at(event));
        }
        setPointedAt(at(event));
      }}
      onPointerUp={() => setDragging(false)}
      onPointerCancel={() => setDragging(false)}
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
        <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${share}%`, background: INK }} />
        {tapShare === 0 ? null : (
          <div
            title={silenceSaid(phone, tap, now)}
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              bottom: 0,
              width: `${tapShare}%`,
              background: "repeating-linear-gradient(45deg, #d1d5db 0 3px, #f3f4f6 3px 6px)",
            }}
          />
        )}
      </div>
      {errors.map((shown) => {
        const isOpened = opened?.error === shown.error;
        const lit = isOpened || hovered?.error === shown.error;
        const colour = STATUS_COLOUR[shown.error.status];
        return (
          <button
            type="button"
            key={`${shown.error.kind} ${shown.error.status} ${shown.error.from_s}`}
            data-tick=""
            aria-label={`${shown.error.status} ${shown.error.kind} at ${clock(shown.at)}`}
            onPointerEnter={() => setHovered(shown)}
            onPointerLeave={() => setHovered(null)}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => open(shown)}
            style={{
              padding: 0,
              border: "none",
              background: "transparent",
              position: "absolute",
              left: `${shareOf(shown.at, end)}%`,
              top: 4,
              width: 9,
              height: 16,
              marginLeft: -4.5,
              cursor: "pointer",
              zIndex: lit ? 3 : 2,
            }}
          >
            <span
              style={{
                position: "absolute",
                left: lit ? 2.5 : 3.5,
                bottom: 0,
                width: lit ? 4 : 2,
                height: lit ? 16 : 11,
                borderRadius: 2,
                background: colour,
                boxShadow: isOpened ? `0 0 0 2px #fff, 0 0 0 3.5px ${colour}` : undefined,
                transition: "height 120ms, width 120ms",
              }}
            />
          </button>
        );
      })}
      <div
        style={{
          position: "absolute",
          left: `${share}%`,
          top: TRACK_Y,
          width: dragging ? 16 : 13,
          height: dragging ? 16 : 13,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background: "#fff",
          border: `2px solid ${INK}`,
          boxSizing: "border-box",
          boxShadow: "0 1px 3px #0003",
          pointerEvents: "none",
          zIndex: 4,
          transition: "width 100ms, height 100ms",
        }}
      />
      {pointedAt === null || hovered !== null ? null : (
        <span
          style={{
            position: "absolute",
            left: `${shareOf(pointedAt, end)}%`,
            top: TRACK_Y + 6,
            transform: "translateX(-50%)",
            fontSize: 10,
            color: MUTED,
            fontVariantNumeric: "tabular-nums",
            pointerEvents: "none",
          }}
        >
          {clock(pointedAt)}
        </span>
      )}
      {hovered === null ? null : (
        <div
          style={{
            position: "absolute",
            left: `${hoveredShare}%`,
            bottom: "calc(100% + 2px)",
            transform: `translateX(${hoveredShare > 75 ? "-92%" : hoveredShare < 25 ? "-8%" : "-50%"})`,
            width: 260,
            padding: "8px 10px",
            borderRadius: 8,
            background: INK,
            color: "#fff",
            fontSize: 12,
            boxShadow: "0 8px 24px #0004",
            zIndex: 20,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              fontSize: 10,
              fontWeight: 700,
              letterSpacing: 0.5,
              // Still there's grey would vanish on the dark card.
              color: hovered.error.status === "still there" ? "#cbd5e1" : STATUS_COLOUR[hovered.error.status],
            }}
          >
            {hovered.error.status.toUpperCase()} · {hovered.error.kind.toUpperCase()} · {clock(hovered.at)}
          </div>
          <div style={{ marginTop: 3 }}>{hovered.text}</div>
          <div style={{ opacity: 0.55, marginTop: 4, fontSize: 11 }}>Click to open</div>
        </div>
      )}
    </div>
  );
}
