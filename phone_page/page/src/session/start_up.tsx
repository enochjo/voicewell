import { type ReactNode, useRef } from "react";
import type { Place } from "../core/place";
import { startUpShown } from "../core/start_up";
import { useChanged } from "../look/hooks/changed";
import { useSent } from "../look/hooks/sent";
import { FOLDS, GIVES_WAY, timed, useKeptUntilGone } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFillSteps } from "./hooks/fill_steps";
import "./start_up.css";

const FILLS = timed("--motion-fill", "steady");
const GROWS = timed("--motion-grow", "growing");
const SAYS_ITS_OWN = timed("--motion-take-over", "gently", "--motion-grown-enough");
const fillStep = () => tokenNumber("--fill-step");
const eachFillStep = (step: () => void) => clock.every(fillStep(), step);

export function StartUp({ place }: { readonly place: Place }) {
  const [kept, gone] = useKeptUntilGone(startUpShown(place, clock.now()));
  return kept === null ? null : <Foot place={place} foldedAway={gone} />;
}

function Foot({ place, foldedAway }: { readonly place: Place; readonly foldedAway: () => void }) {
  const { happened } = usePage();
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const words = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const steps = useFillSteps(startUpShown(place, clock.now())?.kind === "filling", eachFillStep);
  const now = startUpShown(place, clock.now() + (steps === 0 ? 0 : fillStep()));
  const waits = now !== null;
  const [shown] = useKeptUntilGone(now);
  const [filling] = useKeptUntilGone(now?.kind === "filling" ? now : null);
  const ready = shown?.kind === "ready";
  useChanged(words, { look: "opacity", ...GIVES_WAY }, ready);
  useChanged(label, { look: "opacity", ...SAYS_ITS_OWN }, ready);
  useSent(() => [[surface.current, "top", held.current]], waits ? null : FOLDS, foldedAway);
  if (shown === null) {
    return null;
  }
  const filled = shown.kind === "ready" ? 1 : shown.filled;
  return (
    <div className={waits ? "start-up" : "start-up folding"} inert={!waits}>
      <div className="start-up-surface" ref={surface}>
        <div className="start-up-held" ref={held}>
          <div className={ready ? "start-up-words over" : "start-up-words"} ref={words} inert={ready}>
            <span role="status">{filling?.status}</span>
            {filling?.cancellable ? (
              <button type="button" className="start-up-cancel" onClick={() => happened({ kind: "cancel_tapped" })}>
                Cancel
              </button>
            ) : null}
          </div>
          <button
            type="button"
            className={ready ? "join-button ready" : "join-button"}
            inert={!ready}
            onClick={() => happened({ kind: "mic_tapped" })}
          >
            <LoadingBar ready={ready} filled={filled} />
            <span className="join-label" ref={label}>
              Join session
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}

function LoadingBar({ ready, filled }: { readonly ready: boolean; readonly filled: number }) {
  const fill = useRef<HTMLSpanElement>(null);
  useChanged(fill, { look: "transform", ...(ready ? GROWS : FILLS) }, `${filled} ${ready}`);
  return (
    <>
      <Growing look="bar-cut" ready={ready}>
        <Growing look="loading-bar" ready={ready}>
          <span className="bar-fill" ref={fill} style={{ transform: `scaleX(${filled})` }} />
        </Growing>
      </Growing>
      <Growing look="bar-top" ready={ready}>
        <Growing look="bar-corner top-left" ready={ready} />
        <Growing look="bar-corner top-right" ready={ready} />
      </Growing>
      <Growing look="bar-corner bottom-left" ready={ready} />
      <Growing look="bar-corner bottom-right" ready={ready} />
    </>
  );
}

function Growing({
  look,
  ready,
  children,
}: {
  readonly look: string;
  readonly ready: boolean;
  readonly children?: ReactNode;
}) {
  const part = useRef<HTMLSpanElement>(null);
  useChanged(part, { look: "transform", ...GROWS }, ready);
  return (
    <span className={ready ? `${look} ready` : look} ref={part}>
      {children}
    </span>
  );
}
