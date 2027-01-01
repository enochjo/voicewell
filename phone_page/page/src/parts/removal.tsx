import { useRef } from "react";
import type { NameShown, RemovalShown } from "../core/removal";
import { usePage } from "../world/page_given";
import { useFocusedUntilTapped } from "./hooks/focused_until_tapped";
import { RemoveIcon } from "./icons";
import "./removal.css";

export function NamesWithX({ names }: { readonly names: readonly NameShown[] }) {
  const { happened } = usePage();
  const note = names.map(({ removal }) => removal.note).find((said) => said !== null) ?? null;
  return (
    <>
      <div className="names">
        {names.map(({ id, name, removal }) =>
          removal.stage === "offered" ? (
            <span key={id} className="name">
              <span className="made-name">{name}</span>
              <button
                type="button"
                className="name-x"
                aria-label={removal.says}
                onClick={() => happened({ kind: "removal_tapped", of: removal.of })}
              >
                <RemoveIcon />
              </button>
            </span>
          ) : (
            <RemoveButton key={id} removal={removal} />
          ),
        )}
      </div>
      <RemovalNote note={note} />
    </>
  );
}

export function RemoveButton({ removal: { of, says, stage } }: { readonly removal: RemovalShown }) {
  const { happened } = usePage();
  const button = useRef<HTMLButtonElement>(null);
  useFocusedUntilTapped(button, () => {
    if (stage === "waiting") {
      happened({ kind: "elsewhere_tapped" });
    }
  });
  return (
    <button
      ref={button}
      type="button"
      className="danger-button button made-name"
      disabled={stage === "asking"}
      onClick={() => happened({ kind: "removal_tapped", of })}
    >
      {says}
    </button>
  );
}

export const RemovalNote = ({ note }: Pick<RemovalShown, "note">) =>
  note === null ? null : (
    <p className="quiet-line removal-note" role="status">
      {note}
    </p>
  );
