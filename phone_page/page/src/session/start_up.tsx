import { type ReactNode, useRef } from "react";
import { type FillingShown, isShownFilling, startUpShown } from "../core/start_up";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { useSent } from "../look/hooks/sent";
import { GIVES_WAY, timed, timedAfter } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { GLIDES } from "./gliding";
import { useFillSteps } from "./hooks/fill_steps";
import { useGrown } from "./hooks/grown";
import "./start_up.css";

const FILLS = timed("--motion-fill", "--ease-steady");
const GROWS = timed("--motion-grow", "--ease-growing");
const SAYS_ITS_OWN = timedAfter({ waits: "--motion-grown-enough", lasts: "--motion-take-over" }, "--ease-gently");
const fillStep = () => tokenNumber("--fill-step");
const eachFillStep = (step: () => void) => clock.every(fillStep(), step);

export function StartUp() {
  const { page } = usePage();
  const [kept, gone] = useKeptUntilGone(startUpShown(page, clock.now()));
  return kept === null ? null : <Foot foldedAway={gone} />;
}

function Foot({ foldedAway }: { readonly foldedAway: () => void }) {
  const { happened, page } = usePage();
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const steps = useFillSteps(isShownFilling(page), eachFillStep);
  const now = startUpShown(page, clock.now() + (steps === 0 ? 0 : fillStep()));
  const waits = now !== null;
  const [shown] = useKeptUntilGone(now);
  const [filling] = useKeptUntilGone(now?.kind === "filling" ? now : null);
  const ready = shown?.kind === "ready";
  const grown = useGrown(label, ready, SAYS_ITS_OWN);
  useSent(() => [{ part: surface.current, line: "top", cuts: held.current }], waits ? null : GLIDES, foldedAway);
  if (shown === null) {
    return null;
  }
  const filled = shown.kind === "ready" ? 1 : shown.filled;
  return (
    <div className={waits ? "start-up" : "start-up folding"} inert={!waits}>
      <div className="start-up-surface" ref={surface}>
        <div className="start-up-held" ref={held}>
          <div className="start-up-join">
            <WhileFilling filling={filling} over={ready} />
            <button
              type="button"
              className={ready ? "join-button ready" : "join-button"}
              inert={!grown}
              onClick={() => happened({ kind: "join_tapped" })}
            >
              <LoadingBar ready={ready} filled={filled} />
              <span className="join-label" ref={label}>
                Join session
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function WhileFilling({ filling, over }: { readonly filling: FillingShown | null; readonly over: boolean }) {
  const { happened } = usePage();
  const words = useRef<HTMLDivElement>(null);
  useChanged(words, { look: "opacity", ...GIVES_WAY, there: null }, over);
  return (
    <div className={over ? "start-up-words over" : "start-up-words"} ref={words} inert={over}>
      <span role="status">{filling?.status}</span>
      {filling?.cancellable ? (
        <button type="button" className="start-up-cancel" onClick={() => happened({ kind: "cancel_tapped" })}>
          Cancel
        </button>
      ) : null}
    </div>
  );
}

function LoadingBar({ ready, filled }: { readonly ready: boolean; readonly filled: number }) {
  const fill = useRef<HTMLSpanElement>(null);
  useChanged(fill, { look: "transform", ...(ready ? GROWS : FILLS), there: null }, `${filled} ${ready}`);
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
  useChanged(part, { look: "transform", ...GROWS, there: null }, ready);
  return (
    <span className={ready ? `${look} ready` : look} ref={part}>
      {children}
    </span>
  );
}
