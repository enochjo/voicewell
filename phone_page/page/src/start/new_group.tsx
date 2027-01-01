import { useRef } from "react";
import type { NewGroupShown, StartShown } from "../core/start";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { MainButton, NameField, QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import "./new_group.css";

export function NewGroup({
  shown: { making, note },
  stillEnding,
}: {
  readonly shown: NewGroupShown;
  readonly stillEnding: StartShown["stillEnding"];
}) {
  const { happened } = usePage();
  const field = useRef<HTMLInputElement>(null);
  useFieldReady(field);
  useFieldLetGo(field, making);
  const create = () => happened({ kind: "group_named", name: field.current?.value ?? "" });
  return (
    <form
      className="new-group"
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
      {[note, stillEnding].map((line) =>
        line === null ? null : (
          <p key={line} className="quiet-line" role="status">
            {line}
          </p>
        ),
      )}
    </form>
  );
}
