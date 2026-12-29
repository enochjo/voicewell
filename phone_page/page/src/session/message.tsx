import { type ReactNode, type RefObject, useRef } from "react";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { timed } from "../look/motion";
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
  rises,
  continues,
  whose,
  bubble: outside,
  children,
}: {
  readonly circle: ReactNode;
  readonly rises: boolean;
  readonly continues: boolean;
  readonly whose: DrawnFor;
  readonly bubble: RefObject<HTMLDivElement | null> | null;
  readonly children: ReactNode;
}) {
  const message = useRef<HTMLDivElement>(null);
  const inside = useRef<HTMLDivElement>(null);
  const bubble = outside ?? inside;
  const circlePlace = useRef<HTMLDivElement>(null);
  useCameIn(message, rises ? RISES : null);
  const looks = ["message", whose, continues && "continues"];
  const around = { bubble, circlePlace, continues };
  return (
    <div className={looks.filter(Boolean).join(" ")} ref={message}>
      <div className="bubble" ref={bubble} {...markedAs("bubble")}>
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

export function VoicewellsBubble({ rises, children }: { readonly rises: boolean; readonly children: ReactNode }) {
  return (
    <Message circle={VOICEWELLS_CIRCLE} rises={rises} continues={false} whose="voicewell" bubble={null}>
      {VOICEWELLS_NAME}
      {children}
    </Message>
  );
}
