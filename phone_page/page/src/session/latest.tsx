import { useRef } from "react";
import { useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FADES_IN, GIVES_WAY } from "../look/motion";
import { LatestIcon } from "../parts/icons";
import { useFocusPassedOn } from "./hooks/focus_passed_on";
import "./latest.css";

interface LatestGiven {
  readonly shows: boolean;
  readonly under: boolean;
  readonly newest: () => HTMLElement | undefined;
  readonly tapped: () => void;
}

export function Latest(given: LatestGiven) {
  const [kept, gone] = useKeptUntilGone(given.shows || null);
  return kept === null ? null : <LatestButton {...given} gone={gone} />;
}

function LatestButton({ shows, under, newest, tapped, gone }: LatestGiven & { readonly gone: () => void }) {
  const button = useRef<HTMLButtonElement>(null);
  useCameIn(button, FADES_IN);
  useChanged(button, { look: "opacity", ...GIVES_WAY, there: shows ? null : gone }, shows);
  useFocusPassedOn(button, newest, !shows);
  return (
    <button
      type="button"
      className={shows ? "latest" : "latest going"}
      inert={under}
      onClick={({ currentTarget }) => {
        if (shows) {
          currentTarget.focus({ preventScroll: true });
          tapped();
        }
      }}
      ref={button}
    >
      <LatestIcon />
      Latest
    </button>
  );
}
