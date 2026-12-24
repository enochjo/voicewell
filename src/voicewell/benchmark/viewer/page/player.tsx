// The session's clock as a Clip plays: its Recordings heard one Phone at a time, and time running on in silence where the
// Phone heard has no sound, before its tap or while its Recording loads.
import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from "react";
import { recordingAt, sessionAt } from "./session_clock";
import type { ViewerClip, ViewerPhone } from "./viewer_file";

// A Clip playing: the session's moment shown and its end, in seconds; whether it plays; playing or pausing it; moving it,
// paused, to a moment; and the Phone heard, by its place, and hearing another, which keeps the moment and plays on.
export interface Player {
  readonly moment: number;
  readonly end: number;
  readonly playing: boolean;
  readonly toggle: () => void;
  readonly seek: (at: number) => void;
  readonly heard: number;
  readonly hear: (phone: number) => void;
}

// What gives the session's moment: the Recording, playing or paused; or, while it can't, a moment held still, or time
// run on in silence from one, since the page's clock read `startedAt`, in milliseconds.
type Time =
  | { readonly by: "recording" }
  | { readonly by: "holding"; readonly at: number }
  | { readonly by: "silence"; readonly from: number; readonly startedAt: number };

// `clip` playing to the session's `end`, paused at the moment `first` at first, and its sound, drawn once anywhere.
export function usePlayer(clip: ViewerClip, end: number, first: number): readonly [Player, ReactNode] {
  // One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const audio = useRef<HTMLAudioElement>(null);
  const recording = () => audio.current as HTMLAudioElement;
  const [heard, setHeard] = useState(0);
  const phone = clip.phones[heard] as ViewerPhone;
  // The Phone whose Recording the audio player holds, as its time is on that Phone's clock; null while one loads.
  const loaded = useRef<ViewerPhone | null>(null);
  const time = useRef<Time>({ by: "holding", at: first });
  const [shown, setShown] = useState({ moment: first, playing: false });

  const now = () => {
    const { current } = time;
    switch (current.by) {
      case "holding":
        return current.at;
      case "silence":
        // Time runs at the Recording's own speed.
        return current.from + (performance.now() - current.startedAt) / 1000;
      case "recording":
        // At its end is the session's end, so the place shows what arrived after it, such as the Voice names.
        return recording().ended ? end : sessionAt(loaded.current as ViewerPhone, recording().currentTime);
    }
  };
  const isPlaying = () => time.current.by === "silence" || !recording().paused;
  // Gives time to the Recording at the session's moment `session`, unless it isn't loaded or that is before its tap.
  const givenToRecording = (session: number): boolean => {
    const second = loaded.current === null ? -1 : recordingAt(loaded.current, session);
    if (second < 0) {
      return false;
    }
    time.current = { by: "recording" };
    recording().currentTime = second;
    return true;
  };
  const seek = (session: number) => {
    recording().pause();
    if (!givenToRecording(session)) {
      time.current = { by: "holding", at: session };
    }
  };
  // From the moment shown, or from the start once at the end; the Recording takes over where it holds it.
  const runOn = (from: number) => {
    time.current = { by: "silence", from: from >= end ? 0 : from, startedAt: performance.now() };
  };
  const toggle = () => {
    if (!isPlaying()) {
      runOn(now());
    } else if (time.current.by === "recording") {
      recording().pause();
    } else {
      time.current = { by: "holding", at: now() };
    }
  };
  const hear = (next: number) => {
    const from = now();
    const wasPlaying = isPlaying();
    recording().pause();
    loaded.current = null;
    time.current = { by: "holding", at: from };
    if (wasPlaying) {
      runOn(from);
    }
    setHeard(next);
  };
  const follow = useEffectEvent(() => {
    if (time.current.by === "silence" && givenToRecording(now())) {
      void recording().play();
    }
    setShown({ moment: now(), playing: isPlaying() });
  });
  useEffect(() => {
    let frame = requestAnimationFrame(function each() {
      follow();
      frame = requestAnimationFrame(each);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  // The space bar plays and pauses, unless a drop-down, which has its own use of it, has the keyboard.
  const press = useEffectEvent((event: KeyboardEvent) => {
    if (event.key === " " && !(event.target instanceof HTMLSelectElement)) {
      event.preventDefault();
      toggle();
    }
  });
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => press(event);
    window.addEventListener("keydown", pressed);
    return () => window.removeEventListener("keydown", pressed);
  }, []);
  return [
    { ...shown, end, toggle, seek, heard, hear },
    // biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions.
    <audio
      key="sound"
      ref={audio}
      src={`/recordings/${clip.name}/${phone.name}`}
      onLoadedMetadata={() => {
        loaded.current = phone;
        if (time.current.by === "holding") {
          givenToRecording(time.current.at);
        }
      }}
      style={{ display: "none" }}
    />,
  ];
}
