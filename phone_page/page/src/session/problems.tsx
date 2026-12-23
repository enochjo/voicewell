// What is wrong in a session. Voicewell says each in a Bubble of its own at the conversation's end, until it is put right.
import { type RefObject, useLayoutEffect, useRef, useState } from "react";
import { type Timed, useChanged } from "../look/motion";
import { QuietButton } from "../parts/parts";
import type { PlaceOf } from "../pure_piece/place";
import { type ProblemShown, problemsShown } from "../pure_piece/problems";
import { usePage } from "../world/page_given";
import { useClosedUp } from "./following";
import { VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";

const GOES: Timed = { lasts: "--motion-go", eases: "gently" };

/**
 * Everything wrong on `place`, at the end of `session`. One put right fades, then what is around it closes up. While the
 * session is `held` still, under what is open over it, that waits.
 */
export function Problems({
  place,
  held,
  session,
}: {
  readonly place: PlaceOf<"in_session">;
  readonly held: boolean;
  readonly session: RefObject<HTMLElement | null>;
}) {
  // In the order they came, so a new one pushes no other down. Each stays until it has faded.
  const [said, setSaid] = useState<ReadonlyMap<ProblemShown["kind"], ProblemShown>>(new Map());
  const wrong = new Map(problemsShown(place).map((problem) => [problem.kind, problem]));
  if ([...wrong.keys()].some((kind) => !said.has(kind))) {
    setSaid(new Map([...said, ...wrong]));
  }
  const last = useRef(said.size);
  useClosedUp(session, said.size < last.current);
  useLayoutEffect(() => {
    last.current = said.size;
  });
  const drawn = [...said].map(([kind, last]) => (
    <Problem
      key={kind}
      problem={wrong.get(kind) ?? last}
      going={!held && !wrong.has(kind)}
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
  useChanged(drawn, "opacity", GOES, [going], going ? gone : undefined);
  const { tapped } = button;
  return (
    <div className={going ? "problem going" : "problem"} inert={going} ref={drawn} {...markedAs("problem")}>
      <VoicewellsBubble rises>
        <div className="voicewell-says" role="status">
          <p>{line}</p>
          <QuietButton onClick={tapped === null ? null : () => happened(tapped)}>{button.label}</QuietButton>
        </div>
      </VoicewellsBubble>
    </div>
  );
}
