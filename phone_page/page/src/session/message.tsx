import { type ReactNode, type RefObject, useRef } from "react";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { timed } from "../look/motion";
import { DashedShape, InkedShape } from "./shape";
import "./message.css";

const RISES: Arrival = {
  from: { opacity: 0, transform: "translateY(var(--rise-from))" },
  ...timed("--motion-rise", "gently"),
};

export function Message({
  circle,
  rises,
  continues,
  whose,
  wide,
  bubble: outside,
  children,
}: {
  readonly circle: ReactNode;
  readonly rises: boolean;
  readonly continues: boolean;
  readonly whose: "named" | "unidentified" | "voicewell";
  readonly wide: boolean;
  readonly bubble: RefObject<HTMLDivElement | null> | null;
  readonly children: ReactNode;
}) {
  const message = useRef<HTMLDivElement>(null);
  const inside = useRef<HTMLDivElement>(null);
  const bubble = outside ?? inside;
  const circlePlace = useRef<HTMLDivElement>(null);
  useCameIn(message, rises ? RISES : null);
  const looks = ["message", whose, continues && "continues", wide && "wide"];
  const around = { bubble, circlePlace, continues };
  return (
    <div className={looks.filter(Boolean).join(" ")} ref={message}>
      <div className="bubble" ref={bubble}>
        {children}
      </div>
      <div className="circle-place" ref={circlePlace}>
        {circle}
      </div>
      {whose === "named" ? <InkedShape {...around} /> : null}
      {whose === "unidentified" ? <DashedShape {...around} /> : null}
    </div>
  );
}

export const VOICEWELLS_CIRCLE = <span className="circle voicewell">V</span>;
export const VOICEWELLS_NAME = <div className="speaker voicewell">Voicewell</div>;

export function VoicewellsBubble({ rises, children }: { readonly rises: boolean; readonly children: ReactNode }) {
  return (
    <Message circle={VOICEWELLS_CIRCLE} rises={rises} continues={false} whose="voicewell" wide={true} bubble={null}>
      {VOICEWELLS_NAME}
      {children}
    </Message>
  );
}
