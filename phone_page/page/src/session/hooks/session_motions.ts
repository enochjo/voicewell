import { createContext, useContext, useRef } from "react";
import { type BesideTheTab, besideTheTab } from "../beside_the_tab";
import { type BubbleSlides, bubbleSlides } from "../bubble_slides";

export interface SessionMotions {
  readonly tab: BesideTheTab;
  readonly slides: BubbleSlides;
}

const Given = createContext<SessionMotions | null>(null);

export const SessionMotionsGivenTo = Given.Provider;

export function useNewSessionMotions(): SessionMotions {
  const motions = useRef<SessionMotions | null>(null);
  motions.current ??= { tab: besideTheTab(), slides: bubbleSlides() };
  return motions.current;
}

export function useSessionMotions(): SessionMotions {
  const given = useContext(Given);
  if (given === null) {
    throw new Error("Only a part of an open session moves with it");
  }
  return given;
}
