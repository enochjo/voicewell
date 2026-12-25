import { type ReactNode, useRef, useState } from "react";
import type { Place } from "../core/place";
import { startUpShown } from "../core/start_up";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useSent } from "../look/hooks/sent";
import { FOLDS, GIVES_WAY, timed, useKeptUntilGone } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { QuietButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFillSteps } from "./hooks/fill_steps";
import "./start_up.css";

const FILLS = timed("--motion-fill", "steady");
const GROWS = timed("--motion-grow", "growing");
const SAYS_ITS_OWN = timed("--motion-take-over", "gently", "--motion-grown-enough");
const COMES_BESIDE_IT: Arrival = { from: { opacity: 0 }, ...SAYS_ITS_OWN };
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
  const [grown, setGrown] = useState(ready);
  useChanged(words, { look: "opacity", ...GIVES_WAY }, ready);
  useChanged(label, { look: "opacity", ...SAYS_ITS_OWN }, ready, () => setGrown(ready));
  useSent(() => [[surface.current, "top", held.current]], waits ? null : FOLDS, foldedAway);
  if (shown === null) {
    return null;
  }
  const filled = shown.kind === "ready" ? 1 : shown.filled;
  return (
    <div className={waits ? "start-up" : "start-up folding"} inert={!waits}>
      <div className="start-up-surface" ref={surface}>
        <div className="start-up-held" ref={held}>
          {shown.micAsks === null ? null : <p className="start-up-asks">{shown.micAsks}</p>}
          <div className="start-up-join">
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
              inert={!(ready && grown)}
              onClick={() => happened({ kind: "join_tapped", mic: true })}
            >
              <LoadingBar ready={ready} filled={filled} />
              <span className="join-label" ref={label}>
                Join session
              </span>
            </button>
          </div>
          {ready ? <JoinWithoutMic /> : null}
        </div>
      </div>
    </div>
  );
}

function JoinWithoutMic() {
  const { happened } = usePage();
  const button = useRef<HTMLDivElement>(null);
  useCameIn(button, COMES_BESIDE_IT);
  return (
    <div className="start-up-without" ref={button}>
      <QuietButton onClick={() => happened({ kind: "join_tapped", mic: false })}>Join without mic</QuietButton>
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
