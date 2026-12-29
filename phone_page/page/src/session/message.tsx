import { type ReactNode, type RefObject, useRef } from "react";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import type { Whether } from "../look/hooks/looks";
import { timed } from "../look/motion";
import { worn } from "../look/worn";
import type { Around } from "./hooks/drawn_around";
import { markedAs } from "./session_parts";
import { DashedShape, InkedShape } from "./shape";
import "./message.css";

const RISES: Arrival = {
  from: { opacity: 0, transform: "translateY(var(--rise-from))" },
  ...timed("--motion-rise", "--ease-gently"),
};

type DrawnFor = "named" | "unidentified" | "voicewell";

function shapeOf(whose: DrawnFor, around: Around): ReactNode {
  switch (whose) {
    case "named":
      return <InkedShape {...around} />;
    case "unidentified":
      return <DashedShape {...around} />;
    case "voicewell":
      return null;
  }
}

export function Message({
  circle,
  comes,
  run,
  whose,
  bubble: { holds, drawn },
  children,
}: {
  readonly circle: ReactNode;
  readonly comes: Whether;
  readonly run: "opens" | "continues";
  readonly whose: DrawnFor;
  readonly bubble: { readonly holds: "words" | "sheets"; readonly drawn: RefObject<HTMLDivElement | null> | null };
  readonly children: ReactNode;
}) {
  const message = useRef<HTMLDivElement>(null);
  const inside = useRef<HTMLDivElement>(null);
  const bubble = drawn ?? inside;
  const circlePlace = useRef<HTMLDivElement>(null);
  useCameIn(message, RISES, comes);
  const continues = run === "continues";
  const around = { bubble, circlePlace, continues };
  return (
    <div className={worn("message", whose, continues ? "continues" : null)} ref={message}>
      <div className={holds === "sheets" ? "bubble holds-sheets" : "bubble"} ref={bubble} {...markedAs("bubble")}>
        {children}
      </div>
      <div className="circle-place" ref={circlePlace}>
        {circle}
      </div>
      {shapeOf(whose, around)}
    </div>
  );
}

export const VOICEWELLS_CIRCLE = <span className="circle voicewell">V</span>;
export const VOICEWELLS_NAME = <div className="speaker voicewell">Voicewell</div>;

export function VoicewellsBubble({ comes, children }: { readonly comes: Whether; readonly children: ReactNode }) {
  return (
    <Message
      circle={VOICEWELLS_CIRCLE}
      comes={comes}
      run="opens"
      whose="voicewell"
      bubble={{ holds: "words", drawn: null }}
    >
      {VOICEWELLS_NAME}
      {children}
    </Message>
  );
}
