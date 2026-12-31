import { useRef } from "react";
import type { ProblemShown } from "../core/problems";
import { useChanged } from "../look/hooks/changed";
import { timed } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { useUntilLetGo } from "./hooks/until_let_go";
import { VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";

const GOES = timed("--motion-go", "--ease-gently");

export function Problems({ problems, held }: { readonly problems: readonly ProblemShown[]; readonly held: boolean }) {
  const wrong = new Map(problems.map((problem) => [problem.kind, problem]));
  const { held: said, letGo } = useUntilLetGo(wrong);
  const drawn = [...said].map(([kind, last]) => (
    <Problem key={kind} problem={wrong.get(kind) ?? last} going={!(held || wrong.has(kind))} gone={() => letGo(kind)} />
  ));
  return drawn.length === 0 ? null : <div className="problems">{drawn}</div>;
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
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, { look: "opacity", ...GOES, there: going ? gone : null }, going);
  return (
    <div className={going ? "problem going" : "problem"} inert={going} ref={drawn} {...markedAs("problem")}>
      <VoicewellsBubble rises={true}>
        <div className="voicewell-says" role="status">
          {line === null ? null : <p>{line}</p>}
          {button === null ? null : <ProblemsButton button={button} />}
        </div>
      </VoicewellsBubble>
    </div>
  );
}

function ProblemsButton({ button: { label, tapped } }: { readonly button: NonNullable<ProblemShown["button"]> }) {
  const { happened } = usePage();
  return <QuietButton onClick={tapped === null ? null : () => happened(tapped)}>{label}</QuietButton>;
}
