import { type ReactNode, useRef } from "react";
import { JOINS_SHOWN } from "../core/joining";
import { type FillingShown, isShownFilling, startUpShown } from "../core/start_up";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone, useLastShown } from "../look/hooks/kept";
import { useSent } from "../look/hooks/sent";
import { FOLDS, GIVES_WAY, timed, timedAfter } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import { QuietButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useStepping } from "./hooks/fill_steps";
import { useGrown } from "./hooks/grown";
import "./start_up.css";

const FILLS = timed("--motion-fill", "--ease-steady");
const GROWS = timed("--motion-grow", "--ease-growing");
const SAYS_ITS_OWN = timedAfter({ waits: "--motion-grown-enough", lasts: "--motion-take-over" }, "--ease-gently");
const COMES_BESIDE_IT: Arrival = { from: { opacity: 0 }, ...SAYS_ITS_OWN };
const fillStep = () => tokenNumber("--fill-step");
const eachFillStep = (step: () => void) => clock.every(fillStep(), step);

export function StartUp() {
  const { page, drawAgain } = usePage();
  const [kept, gone] = useKeptUntilGone(startUpShown(page, clock.now()), drawAgain);
  return kept === null ? null : <Foot foldedAway={gone} />;
}

function Foot({ foldedAway }: { readonly foldedAway: () => void }) {
  const { happened, page, drawAgain } = usePage();
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const steps = useStepping(isShownFilling(page), eachFillStep, drawAgain);
  const now = startUpShown(page, clock.now() + (steps ? fillStep() : 0));
  const waits = now !== null;
  const shown = useLastShown(now);
  const filling = useLastShown(now?.kind === "filling" ? now : null);
  const ready = shown?.kind === "ready";
  const { hasGrown, grown } = useGrown(ready, drawAgain);
  useChanged(label, { look: "opacity", ...SAYS_ITS_OWN, there: grown }, ready);
  useSent(() => [{ part: surface.current, line: "top", cuts: held.current }], waits ? null : FOLDS, foldedAway);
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
            <WhileFilling filling={filling} over={ready} />
            <button
              type="button"
              className={ready ? "join-button ready" : "join-button"}
              inert={!(ready && hasGrown)}
              onClick={() => happened({ kind: "join_tapped", mic: true })}
            >
              <LoadingBar ready={ready} filled={filled} />
              <span className="join-label" ref={label}>
                {JOINS_SHOWN.withMic}
              </span>
            </button>
          </div>
          {ready ? <JoinWithoutMic /> : null}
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

function JoinWithoutMic() {
  const { happened } = usePage();
  const button = useRef<HTMLDivElement>(null);
  useCameIn(button, COMES_BESIDE_IT);
  return (
    <div className="start-up-without" ref={button}>
      <QuietButton onClick={() => happened({ kind: "join_tapped", mic: false })}>{JOINS_SHOWN.withoutMic}</QuietButton>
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
