import type { Player } from "./hooks/use_player";
import { INK, MUTED, RULE } from "./looks";
import { errorsAround, type ShownError } from "./run_shown";
import { Scrubber } from "./scrubber";
import { clock } from "./session_clock";
import { Stepper } from "./stepper";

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

function Icon({ shape, colour }: { readonly shape: "play" | "pause"; readonly colour: string }) {
  const drawn = { play: "M2.5 0 L10.5 6 L2.5 12 Z", pause: "M1.5 0 H4.5 V12 H1.5 Z M7.5 0 H10.5 V12 H7.5 Z" };
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" style={{ display: "block" }}>
      <path d={drawn[shape]} fill={colour} />
    </svg>
  );
}

export function PlayerBar({
  errors,
  opened,
  open,
  player,
}: {
  readonly errors: readonly ShownError[];
  readonly opened: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly player: Player;
}) {
  const { previous, next } = errorsAround({ errors, opened, now: player.moment });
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
        phone={player.heard}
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
