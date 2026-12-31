import { type PointerEvent, useId, useRef } from "react";
import type { SizesShown } from "../core/speech_models";
import { useChanged } from "../look/hooks/changed";
import { TURNS } from "../look/motion";
import { usePage } from "../world/page_given";
import "./size_switch.css";

export function SizeSwitch({ of: { kind, name, model, sizes, chosen } }: { readonly of: SizesShown }) {
  const { happened } = usePage();
  const id = useId();
  const thumb = useRef<HTMLSpanElement>(null);
  useChanged(thumb, { look: "transform", ...TURNS, there: null }, chosen);
  const chooses = (size: SizesShown["chosen"]) => happened({ kind: "model_size_chosen", of: kind, size });
  return (
    <div className="size-switch">
      <p className="size-switch-words" id={id}>
        <span className="size-switch-name">{name}</span> <span className="quiet-line">{model}</span>{" "}
        <span className="quiet-line size-switch-counts">Parameters</span>
      </p>
      <fieldset
        className="size-track"
        style={{ gridTemplateColumns: `repeat(${sizes.length}, 1fr)` }}
        aria-labelledby={id}
        onPointerDown={(event) => {
          if (sizeUnder(event, sizes) === chosen) {
            event.currentTarget.setPointerCapture(event.pointerId);
          }
        }}
        onPointerMove={(event) => {
          const under = event.currentTarget.hasPointerCapture(event.pointerId) ? sizeUnder(event, sizes) : undefined;
          if (under !== undefined && under !== chosen) {
            chooses(under);
          }
        }}
      >
        {sizes.map((size) => (
          <label key={size} className={size === chosen ? "size chosen" : "size"}>
            <input type="radio" name={id} checked={size === chosen} onChange={() => chooses(size)} />
            {size}
          </label>
        ))}
        <span
          className="size-thumb"
          ref={thumb}
          style={{ transform: `translateX(calc(${placeOf(chosen, sizes)} * var(--own-size)))` }}
        />
      </fieldset>
    </div>
  );
}

function placeOf(chosen: SizesShown["chosen"], sizes: SizesShown["sizes"]): number {
  const at = sizes.indexOf(chosen);
  if (at === -1) {
    throw new Error(`${chosen} is chosen, but isn't offered`);
  }
  return at;
}

function sizeUnder({ clientX, currentTarget }: PointerEvent, sizes: SizesShown["sizes"]) {
  const { left, width } = currentTarget.getBoundingClientRect();
  return sizes[Math.floor(((clientX - left) / width) * sizes.length)];
}
