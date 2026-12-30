import { tokenNumber } from "../look/token_values";
import { scrolledTo, scrollTo } from "../world/world";

export interface Scroll {
  readonly from: () => number;
  readonly end: () => number;
  readonly goesTo: (from: number) => void;
  readonly drags: (isDragged: boolean) => void;
  readonly keepsWithin: (end: number) => void;
}

export function scrollOf(session: HTMLElement): Scroll {
  let isDragged = false;
  let owed = 0;
  const owes = (by: number) => {
    owed = by;
    session.style.translate = by === 0 ? "" : `0 ${-by}px`;
  };
  const from = () => scrolledTo() + owed;
  return {
    from,
    end: () => {
      const { bottom } = session.getBoundingClientRect();
      return Math.max(0, bottom + from() - tokenNumber("--visible-height"));
    },
    goesTo: (to) => {
      if (isDragged) {
        owes(to - scrolledTo());
      } else {
        scrollTo(to);
        owes(0);
      }
    },
    drags: (now) => {
      isDragged = now;
    },
    keepsWithin: (end) => {
      const [least, most] = [Math.min(0, -scrolledTo()), Math.max(0, end - scrolledTo())];
      if (owed !== 0) {
        owes(owed > 0 ? Math.min(owed, most) : Math.max(owed, least));
      }
    },
  };
}
