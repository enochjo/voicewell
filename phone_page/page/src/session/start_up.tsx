// How the start is going, at the foot of Voicewell's first Bubble. The loading bar is the Join session button all along,
// showing only its lowest edge. Once the session is ready it grows up into the whole button; joined, it folds away.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { FOLDS, GIVES_WAY, type Timed, useChanged, useKeptUntilGone, useSent } from "../look/motion";
import { tokenNumber } from "../look/token_values";
import type { Place } from "../pure_piece/place";
import { startUpShown } from "../pure_piece/start_up";
import { useClock, usePage } from "../world/page_given";
import "./start_up.css";

// Between two looks at how far the start has got, the bar fills on at one speed.
const FILLS: Timed = { lasts: "--motion-fill", eases: "steady", forGood: true };
// The bar grows up into the button. The words over it go first, and the button's own come last.
const GROWS: Timed = { lasts: "--motion-grow", eases: "growing" };
const SAYS_ITS_OWN: Timed = { lasts: "--motion-take-over", waits: "--motion-grown-enough", eases: "gently" };
// How long from one look at how far the start has got to the next, in seconds.
const fillStep = () => tokenNumber("--fill-step");

/** How the start `place` waits on is going, then Join session once it is ready. It folds away once nothing is waited on. */
export function StartUp({ place }: { readonly place: Place }) {
  const [kept, gone] = useKeptUntilGone(startUpShown(place, useClock().now()));
  // Drawn afresh for each start, so nothing of the last one shows.
  return kept === null ? null : <Foot place={place} foldedAway={gone} />;
}

// The Bubble's foot while `place` waits. It folds away after that, and is then `foldedAway`.
function Foot({ place, foldedAway }: { readonly place: Place; readonly foldedAway: () => void }) {
  const { happened } = usePage();
  const clock = useClock();
  // A bar no one has seen yet, as the session was ready at once, needn't grow.
  const drawnAt = useRef(clock.now());
  const grows = clock.now() > drawnAt.current ? GROWS : null;
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const words = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const [looks, setLooks] = useState(0);
  // First drawn at how far it has got, then sent on to how far it will have got by the next look.
  const now = startUpShown(place, clock.now() + (looks === 0 ? 0 : fillStep()));
  const waits = now !== null;
  const [shown] = useKeptUntilGone(now);
  // Its words are kept too, while they give way to the button.
  const [filling] = useKeptUntilGone(now?.kind === "filling" ? now : null);
  const ready = shown?.kind === "ready";
  useEffect(() => {
    if (ready || !waits) {
      return;
    }
    const lookedAgain = () => setLooks((times) => times + 1);
    lookedAgain();
    return clock.every(fillStep(), lookedAgain);
  }, [clock, ready, waits]);
  useChanged(words, "opacity", grows && GIVES_WAY, [ready]);
  useChanged(label, "opacity", grows && SAYS_ITS_OWN, [ready]);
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
            onClick={() => happened({ kind: "record_tapped" })}
          >
            <LoadingBar ready={ready} filled={filled} grows={grows} />
            <span className="join-label" ref={label}>
              Join session
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}

// The button, `filled` from 0 to 1, showing only its lowest edge until `ready`, then growing as `grows` says, or at once.
// It stays still: what cuts it off slides up, and each corner goes from the bar's roundness to the button's.
function LoadingBar({
  ready,
  filled,
  grows,
}: {
  readonly ready: boolean;
  readonly filled: number;
  readonly grows: Timed | null;
}) {
  const fill = useRef<HTMLSpanElement>(null);
  useChanged(fill, "transform", ready ? grows : FILLS, [filled, ready]);
  const growing = { ready, grows };
  return (
    <>
      <Growing look="bar-cut" {...growing}>
        <Growing look="loading-bar" {...growing}>
          {/* biome-ignore lint/style/noInlineStyles: only how far the bar is filled, known as the page runs. */}
          <span className="bar-fill" ref={fill} style={{ transform: `scaleX(${filled})` }} />
        </Growing>
      </Growing>
      {/* Over what cuts it, not in it, as a cut between two pixels would leave a line of the button's colour. */}
      <Growing look="bar-top" {...growing}>
        <Growing look="bar-corner top-left" {...growing} />
        <Growing look="bar-corner top-right" {...growing} />
      </Growing>
      <Growing look="bar-corner bottom-left" {...growing} />
      <Growing look="bar-corner bottom-right" {...growing} />
    </>
  );
}

// One part of the bar, moving from its place in the bar to its place in the button once `ready`.
function Growing({
  look,
  ready,
  grows,
  children,
}: {
  readonly look: string;
  readonly ready: boolean;
  readonly grows: Timed | null;
  readonly children?: ReactNode;
}) {
  const part = useRef<HTMLSpanElement>(null);
  useChanged(part, "transform", grows, [ready]);
  return (
    <span className={ready ? `${look} ready` : look} ref={part}>
      {children}
    </span>
  );
}
