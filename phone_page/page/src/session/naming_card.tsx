// Naming a Voice, on a small card over the session. Its look is naming_card.css.
import { useId, useLayoutEffect, useRef } from "react";
import { type Arrival, FOLDS, useCameIn, useChanged } from "../look/motion";
import { MainButton, NameField } from "../parts/parts";
import { usePage } from "../world/page_given";
import "./naming_card.css";

const GROWS: Arrival = { from: { transform: "scale(var(--grown-from))" }, ...FOLDS };
const COMES_INTO_SIGHT: Arrival = { from: { opacity: 0 }, lasts: "--motion-grow-in", eases: "gently" };

/**
 * The card naming whoever `said` that. Its field holds `name`, theirs so far, until typed in. The card grows out of
 * `circle()` when first drawn. Once no longer `open`, it shrinks into wherever that then is, and is `gone`.
 */
export function NamingCard({
  open,
  said,
  name,
  circle,
  gone,
}: {
  readonly open: boolean;
  readonly said: string;
  readonly name: string;
  readonly circle: () => Element | null;
  readonly gone: () => void;
}) {
  const { happened } = usePage();
  const title = useId();
  const room = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLFormElement>(null);
  const field = useRef<HTMLInputElement>(null);
  useLayoutEffect(() => {
    if (!open) {
      // The keyboard goes with the card.
      field.current?.blur();
    }
    const from = circle()?.getBoundingClientRect();
    if (from === undefined || room.current === null || card.current === null) {
      return;
    }
    if (open) {
      room.current.style.setProperty("--circle-top", `${from.top}px`);
    }
    const { left, top } = room.current.getBoundingClientRect();
    const across = from.left + from.width / 2 - left - card.current.offsetLeft;
    const down = from.top + from.height / 2 - top - card.current.offsetTop;
    card.current.style.transformOrigin = `${across}px ${down}px`;
  }, [open]);
  useCameIn(card, GROWS);
  useCameIn(card, COMES_INTO_SIGHT);
  useChanged(card, "transform", FOLDS, [open], open ? undefined : gone);
  useChanged(card, "opacity", COMES_INTO_SIGHT, [open]);
  const was = useRef(name);
  useLayoutEffect(() => {
    if (field.current !== null && field.current.value === was.current) {
      field.current.value = name;
    }
    was.current = name;
  }, [name]);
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
          <MainButton onClick={save}>Save</MainButton>
        </form>
      </div>
    </div>
  );
}
