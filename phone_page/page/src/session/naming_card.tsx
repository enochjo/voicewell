import { useId, useRef } from "react";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { timed } from "../look/motion";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { MainButton, NameField, Switch } from "../parts/parts";
import { usePage } from "../world/page_given";
import { useGrowsFrom } from "./hooks/grows_from";
import { useUntouched } from "./hooks/untouched";
import "./naming_card.css";

const GROWS: Arrival = {
  from: { transform: "scale(var(--grown-from))" },
  ...timed("--motion-naming", "--ease-folding"),
};
const COMES_INTO_SIGHT: Arrival = { from: { opacity: 0 }, ...timed("--motion-grow-in", "--ease-gently") };

export function NamingCard({
  open,
  said,
  name,
  remember,
  circle,
  gone,
}: {
  readonly open: boolean;
  readonly said: string;
  readonly name: string;
  readonly remember: boolean;
  readonly circle: () => Element | null;
  readonly gone: () => void;
}) {
  const { happened } = usePage();
  const title = useId();
  const keeps = useId();
  const room = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLFormElement>(null);
  const field = useRef<HTMLInputElement>(null);
  useFieldLetGo(field, !open);
  useGrowsFrom({ circle, room, card }, open);
  useCameIn(card, GROWS);
  useCameIn(card, COMES_INTO_SIGHT);
  useChanged(card, { look: "transform", ...GROWS, there: open ? null : gone }, open);
  useChanged(card, { look: "opacity", ...COMES_INTO_SIGHT, there: null }, open);
  useUntouched(field, name);
  const save = () => happened({ kind: "name_saved", name: field.current?.value ?? "" });
  return (
    <div className={open ? "naming" : "naming shut"} inert={!open}>
      <div className="naming-room" ref={room}>
        <form
          className="naming-card"
          role="dialog"
          aria-modal="true"
          aria-labelledby={title}
          onSubmit={(event) => {
            event.preventDefault();
            save();
          }}
          ref={card}
        >
          <h2 id={title}>Who is this?</h2>
          {said === "" ? null : <p className="naming-said">{`“${said}”`}</p>}
          <NameField field={field} label="Their name" name={name} />
          <button
            type="button"
            className="naming-remember"
            role="switch"
            aria-checked={remember}
            aria-describedby={keeps}
            onClick={() => happened({ kind: "remember_tapped" })}
          >
            Remember this voice
            <Switch on={remember} />
          </button>
          <p className="naming-keeps" id={keeps}>
            Keeps a voiceprint for this Group's next sessions. Ask them first.
          </p>
          <MainButton onClick={save}>Save</MainButton>
        </form>
      </div>
    </div>
  );
}
