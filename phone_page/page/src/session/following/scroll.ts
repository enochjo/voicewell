import { tokenNumber } from "../../look/token_values";
import { scrolledTo, scrollTo } from "../../world/world";

const SEEN_PX = 0.1;

export interface Scroll {
  readonly from: () => number;
  readonly end: () => number;
  readonly wasMoved: (end: number) => boolean;
  readonly scrollsTo: (from: number) => void;
  readonly drawsAt: (from: number) => void;
  readonly glidesTo: (from: number) => void;
}

export function scrollOf(session: HTMLElement): Scroll {
  let owed = 0;
  let last = 0;
  const from = () => scrolledTo() + owed;
  const owes = (by: number) => {
    owed = by;
    session.style.translate = by === 0 ? "" : `0 ${-by}px`;
  };
  return {
    from,
    end: () => {
      const { bottom } = session.getBoundingClientRect();
      return Math.max(0, bottom + from() - tokenNumber("--visible-height"));
    },
    wasMoved: (end) => {
      const now = scrolledTo();
      const isKeptWithin = end < last && now < last && now > end - 1;
      if (isKeptWithin || Math.abs(now - last) < SEEN_PX) {
        return false;
      }
      owes(owed > 0 ? Math.min(owed, Math.max(0, end - now)) : Math.max(owed, Math.min(0, -now)));
      last = now;
      return true;
    },
    scrollsTo: (to) => {
      if (Math.abs(to - scrolledTo()) >= 1) {
        scrollTo(to, "instant");
      }
      owes(0);
      last = scrolledTo();
    },
    drawsAt: (to) => {
      last = scrolledTo();
      owes(to - last);
    },
    glidesTo: (to) => scrollTo(to - owed, tokenNumber("--moves") === 0 ? "instant" : "smooth"),
  };
}
