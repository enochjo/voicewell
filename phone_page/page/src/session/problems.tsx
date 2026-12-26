import { type RefObject, useRef, useState } from "react";
import type { ProblemShown } from "../core/problems";
import { useChanged } from "../look/hooks/changed";
import { useLastDrawn } from "../look/hooks/last_drawn";
import { useSent } from "../look/hooks/sent";
import { FOLDS, timed } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { closeUp } from "./following";
import { useClosedUp } from "./hooks/closed_up";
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
  const [said, setSaid] = useState<ReadonlyMap<ProblemShown["kind"], ProblemShown>>(new Map());
  const wrong = new Map(problems.map((problem) => [problem.kind, problem]));
  if ([...wrong.keys()].some((kind) => !said.has(kind))) {
    setSaid(new Map([...said, ...wrong]));
  }
  const gone = said.size < useLastDrawn(said.size);
  useClosedUp(session, gone, closeUp);
  useSent(() => standingIn(session.current), gone ? FOLDS : null, null);
  const drawn = [...said].map(([kind, last]) => (
    <Problem
      key={kind}
      problem={wrong.get(kind) ?? last}
      going={!(held || wrong.has(kind))}
      gone={() => setSaid((now) => new Map([...now].filter(([each]) => each !== kind)))}
    />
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
  readonly gone: () => void;
}) {
  const { happened } = usePage();
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, { look: "opacity", ...GOES, there: going ? gone : null }, going);
  const { tapped } = button;
  return (
    <div className={going ? "problem going" : "problem"} inert={going} ref={drawn} {...markedAs("problem")}>
      <VoicewellsBubble rises={true}>
        <div className="voicewell-says" role="status">
          <p>{line}</p>
          <QuietButton onClick={tapped === null ? null : () => happened(tapped)}>{button.label}</QuietButton>
        </div>
      </VoicewellsBubble>
    </div>
  );
}
