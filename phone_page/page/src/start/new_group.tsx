import { useRef } from "react";
import type { NewGroupShown } from "../core/start";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { TAKES_OVER } from "../look/motion";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { MainButton, NameField, QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import "./new_group.css";

const COMES_INTO_SIGHT: Arrival = { from: { opacity: 0 }, ...TAKES_OVER };

export function NewGroup({ shown: { making, note } }: { readonly shown: NewGroupShown }) {
  const { happened } = usePage();
  const form = useRef<HTMLFormElement>(null);
  const field = useRef<HTMLInputElement>(null);
  useCameIn(form, COMES_INTO_SIGHT);
  useFieldReady(field);
  useFieldLetGo(field, making);
  const create = () => happened({ kind: "group_named", name: field.current?.value ?? "" });
  return (
    <form
      className="new-group"
      ref={form}
      onSubmit={(event) => {
        event.preventDefault();
        create();
      }}
    >
      <h1 className="sentence-words">Create a Group called</h1>
      <div className="sentence-named">
        <NameField field={field} label="Group name" name="" />
      </div>
      <QuietButton onClick={making ? null : () => happened({ kind: "panel_tapped", opens: "new_group" })}>
        Cancel
      </QuietButton>
      <MainButton onClick={making ? null : create}>Create</MainButton>
      {note === null ? null : (
        <p className="quiet-line" role="status">
          {note}
        </p>
      )}
    </form>
  );
}
