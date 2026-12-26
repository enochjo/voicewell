import { useEffect, useState } from "react";
import type { ViewedClip } from "../viewed_run";
import type { ViewerPhone } from "../viewer_file";
import { Playback, type Played } from "./playback";

export interface Player extends Played {
  readonly end: number;
  readonly toggle: () => void;
  readonly seek: (at: number) => void;
  readonly hear: (phone: ViewerPhone) => void;
}

export function usePlayer(clip: ViewedClip, { end, first }: { readonly end: number; readonly first: number }): Player {
  const [playback] = useState(() => new Playback(clip, { end, first }));
  const [played, setPlayed] = useState(() => playback.played());
  useEffect(() => {
    let frame = requestAnimationFrame(function each() {
      setPlayed(playback.follow());
      frame = requestAnimationFrame(each);
    });
    const pressed = (event: KeyboardEvent) => {
      if (event.key === " " && !(event.target instanceof HTMLSelectElement)) {
        event.preventDefault();
        playback.toggle();
      }
    };
    window.addEventListener("keydown", pressed);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("keydown", pressed);
      playback.stop();
    };
  }, [playback]);
  return {
    ...played,
    end,
    toggle: () => playback.toggle(),
    seek: (at) => playback.seek(at),
    hear: (phone) => playback.hear(phone),
  };
}
