import { type RefObject, useRef } from "react";
import type { ProblemShown } from "../core/problems";
import { useChanged } from "../look/hooks/changed";
import { useTimedSince } from "../look/hooks/last_drawn";
import { type OnceThere, RISING } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { FOLDS, timed } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { closeUp } from "./following";
import { useClosedUp } from "./hooks/closed_up";
import { useEachKeptUntilGone } from "./hooks/each_kept";
import { VoicewellsBubble } from "./message";
import { markedAs, standingIn } from "./session_parts";

const GOES = timed("--motion-go", "--ease-gently");

export function Problems({
  problems,
  held,
  session,
}: {
  readonly problems: readonly ProblemShown[];
  readonly held: boolean;
  readonly session: RefObject<HTMLElement | null>;
}) {
  const { drawAgain } = usePage();
  const wrong = new Map(problems.map((problem) => [problem.kind, problem]));
  const { kept: said, gone: putRight } = useEachKeptUntilGone(wrong, drawAgain);
  const closes = useTimedSince(said, (before) => (said.size < before.size ? FOLDS : null));
  useClosedUp(session, closes, closeUp);
  useSent(() => standingIn(session.current), closes, null);
  const drawn = [...said].map(([kind, problem]) => (
    <Problem key={kind} problem={problem} going={!(held || wrong.has(kind))} gone={putRight(kind)} />
  ));
  return drawn.length === 0 ? null : (
    <div className="problems" {...markedAs("problems")}>
      {drawn}
    </div>
  );
}

function Problem({
  problem: { line, button },
  going,
  gone,
}: {
  readonly problem: ProblemShown;
  readonly going: boolean;
  readonly gone: OnceThere;
}) {
  const { happened } = usePage();
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, { look: "opacity", ...GOES, there: going ? gone : null }, going);
  const { tapped } = button;
  return (
    <div className={going ? "problem going" : "problem"} inert={going} ref={drawn} {...markedAs("problem")}>
      <VoicewellsBubble comes={RISING}>
        <div className="voicewell-says" role="status">
          <p>{line}</p>
          <QuietButton onClick={tapped === null ? null : () => happened(tapped)}>{button.label}</QuietButton>
        </div>
      </VoicewellsBubble>
    </div>
  );
}
